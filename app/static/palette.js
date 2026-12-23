/*
 * palette.js: the commands of the field « Rechercher » (step 49; without a window of its own since
 * step 86, the field and its panel are those of recherche.js).
 *
 * EditorPalette.refresh(ready) reads the commands and the recent files again (at each opening of the
 * panel; ready() once the recent files are there); EditorPalette.matches(text) gives those the text
 * names: [{name, hint, disabled, icon, run}]. The commands are the buttons of the editor itself:
 * those of the tasks (Editor.registerTool, button.cmd "tool-<id>", named by aria-label) and those
 * of the bar and of the zoom (#btn-open, #btn-new, #btn-save..., named by their title). The name
 * shown is compared, case and accents ignored. A command that cannot run is given disabled: its
 * button disabled, or, while no document is open, any command out of WITHOUT_DOCUMENT.
 *
 * A number alone proposes « Aller à la page N » (Editor.showAt, as the field #zoom-goto does; a
 * number outside the document says so), with the commands and recent files whose name holds it.
 * A name matching a recent file proposes to open it when
 * GET /api/recents answers (step 47; asked quiet, nothing proposed when it fails or is absent):
 * Editor.tabs.openPath in the window with tabs, else Editor._openPath.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const BAR = ["btn-open", "btn-new", "btn-save", "btn-save-as", "btn-save-light", "btn-save-locked", "btn-save-biffed", "btn-save-back", "btn-print", "btn-share", "btn-close", "btn-undo",
    "btn-redo", "btn-zoom-in", "btn-zoom-out", "btn-fit", "btn-zoom-reset", "btn-one-page", "btn-two-pages",
    "btn-theme", "e80-rail", "btn-about"];
  const MAX_SHOWN = 50;
  // The only commands that serve while no document is open; every other one is greyed then,
  // whatever the state of its button (some buttons of a task stay enabled with no document).
  const WITHOUT_DOCUMENT = new Set(["btn-open", "btn-new", "btn-save-back", "btn-theme", "e80-rail", "btn-about",
    "tool-images-to-pdf"]);
  const unavailable = (b) => b.disabled || (!Editor.state.doc && !WITHOUT_DOCUMENT.has(b.id));

  const fold = (s) => s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/\s+/g, " ").trim();

  let commands = [];   // [{name, task, button}]
  let recents = [];    // [{path, name, folder}]

  function nameOf(b) {
    const raw = b.getAttribute("aria-label") || b.getAttribute("title") || b.textContent;
    // the shortcut written in the title stays out of the name: « Ouvrir (Ctrl+O) » -> « Ouvrir »
    return raw.replace(/\s*\((Ctrl|Échap|Maj)[^)]*\)\s*$/, "").replace(/\s+/g, " ").trim();
  }

  // the task a command belongs to, as the rail names it (« Convertir »)
  function taskOf(b) {
    const holder = b.closest("[data-task]");
    const task = holder && $("task-" + holder.dataset.task);
    return task ? task.title : "";
  }

  function readCommands() {
    const seen = new Set();
    const out = [];
    const add = (b) => {
      if (!b || seen.has(b.id)) return;
      const name = nameOf(b);
      if (!name) return;
      seen.add(b.id);
      out.push({ name, task: taskOf(b), button: b });
    };
    BAR.forEach((id) => add($(id)));
    document.querySelectorAll('button.cmd[id^="tool-"]').forEach(add);
    return out;
  }

  async function readRecents(ready) {
    try {
      const reply = await Editor.api("/api/recents", { quiet: true, background: true });
      const items = reply && Array.isArray(reply.recents) ? reply.recents : [];
      recents = items.filter((r) => r && typeof r.path === "string" && r.path && !r.missing)
        .map((r) => ({ path: r.path, name: typeof r.name === "string" && r.name ? r.name : r.path.split(/[\\/]/).pop(),
                       folder: typeof r.folder === "string" ? r.folder : "" }));
    } catch (e) {
      recents = [];
    }
    if (ready) ready();
  }

  // a command of a task opens its task first, as the rail and a click on its row would
  function runCommand(button) {
    const holder = button.closest("[data-task]");
    if (holder && typeof Editor.openTask === "function" && button.id.startsWith("tool-")) Editor.openTask(holder.dataset.task);
    button.click();
  }

  function goTo(n) {
    const doc = Editor.state.doc;
    if (!doc) return;
    if (n < 1 || n > doc.page_count) return;
    const slot = document.querySelector('#page-column .page-slot[data-page="' + (n - 1) + '"]');
    if (!slot) return;
    const pad = parseFloat(getComputedStyle($("viewer")).paddingTop) || 0;
    Editor.showAt(n - 1, slot.offsetTop - pad, null);
  }

  function openRecent(path) {
    if (Editor.tabs && typeof Editor.tabs.openPath === "function") Editor.tabs.openPath(path);
    else if (typeof Editor._openPath === "function") Editor._openPath(path);
  }

  function matches(text) {
    const q = fold(text);
    const shown = [];
    if (/^\d+$/.test(q)) {
      const n = Number(q);
      const doc = Editor.state.doc;
      const ok = !!doc && n >= 1 && n <= doc.page_count;
      shown.push({
        // the digits typed, never Number(q) written back: from 10^21 on it reads « 1e+21 » (B07)
        name: "Aller à la page " + q.replace(/^0+(?=\d)/, ""),
        hint: !doc ? "aucun document ouvert" : ok ? "" : "le document a " + doc.page_count + (doc.page_count > 1 ? " pages" : " page"),
        disabled: !ok, icon: null, run: () => goTo(n),
      });
    }
    for (const c of commands) {
      if (q && !fold(c.name).includes(q)) continue;
      shown.push({ name: c.name, hint: c.task, disabled: unavailable(c.button), icon: c.button.querySelector("svg.ic"),
        run: () => runCommand(c.button) });
    }
    // a number is also a name: the recent files named by its digits are proposed too
    if (q) {
      for (const r of recents) {
        if (!fold(r.name).includes(q)) continue;
        shown.push({ name: "Ouvrir " + r.name, hint: r.folder, disabled: false, icon: null, run: () => openRecent(r.path) });
      }
    }
    return shown.slice(0, MAX_SHOWN);
  }

  window.EditorPalette = {
    matches,
    refresh(ready) { commands = readCommands(); readRecents(ready); },
  };
})();
