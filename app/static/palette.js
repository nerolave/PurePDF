/*
 * palette.js: the palette of commands (step 49), opened by Ctrl+K.
 *
 * A modal <dialog id="palette"> holds a field (role combobox) and the list of the commands
 * (role listbox, the option chosen given by aria-activedescendant). The commands are the buttons
 * of the editor itself, read at each opening: those of the tasks (Editor.registerTool, button.cmd
 * "tool-<id>", named by aria-label) and those of the bar and of the zoom (#btn-open, #btn-new,
 * #btn-save..., named by their title). Typing filters them by their name shown, case and accents
 * ignored; the arrows choose, Entrée runs the command chosen as a click on its button does, Échap
 * closes. A command that cannot run is shown greyed (aria-disabled) and Entrée does not run it:
 * its button disabled, or, while no document is open, any command out of WITHOUT_DOCUMENT.
 *
 * A number alone proposes « Aller à la page N » (Editor.showAt, as the field #zoom-goto does; a
 * number outside the document says so), with the commands and recent files whose name holds it.
 * A name matching a recent file proposes to open it when
 * GET /api/recents answers (step 47; asked quiet, nothing proposed when it fails or is absent):
 * Editor.tabs.openPath in the window with tabs, else Editor._openPath.
 *
 * Ctrl+K stays with a control that keeps its keys (see recherche.js): an event whose default is
 * prevented, a composition, a dialog open, a text area or a content editable element.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const BAR = ["btn-open", "btn-new", "btn-save", "btn-save-as", "btn-print", "btn-close", "btn-undo",
    "btn-redo", "btn-zoom-in", "btn-zoom-out", "btn-fit", "btn-zoom-reset", "btn-two-pages", "btn-theme",
    "btn-about"];
  const MAX_SHOWN = 50;
  // The only commands that serve while no document is open; every other one is greyed then,
  // whatever the state of its button (some buttons of a task stay enabled with no document).
  const WITHOUT_DOCUMENT = new Set(["btn-open", "btn-new", "btn-theme", "btn-about",
    "tool-images-to-pdf"]);
  const unavailable = (b) => b.disabled || (!Editor.state.doc && !WITHOUT_DOCUMENT.has(b.id));

  const style = document.createElement("style");
  style.textContent = [
    "#palette{width:520px;top:12vh;margin-top:0}",
    "#palette > div{padding:12px 12px 10px}",
    "#palette-input{width:100%}",
    "#palette-list{list-style:none;margin:8px 0 0;padding:0;max-height:50vh;overflow:auto}",
    "#palette-list li{padding:7px 10px;border-radius:var(--r);cursor:pointer;color:var(--text);font-size:13px}",
    "#palette-list li[aria-selected=true]{background:var(--accent-soft);box-shadow:inset 3px 0 0 var(--accent)}",
    "#palette-list li[aria-disabled=true]{color:var(--muted);opacity:.6;cursor:default}",
    "#palette-list li small{color:var(--muted);margin-left:8px}",
    "#palette-empty{color:var(--muted);font-size:12.5px;padding:8px 10px 2px;margin:0}",
  ].join("\n");
  document.head.appendChild(style);

  const dialog = document.createElement("dialog");
  dialog.id = "palette";
  dialog.setAttribute("aria-label", "Palette de commandes");
  const box = document.createElement("div");
  const input = document.createElement("input");
  input.id = "palette-input";
  input.type = "text";
  input.autocomplete = "off";
  input.spellcheck = false;
  input.placeholder = "Commande, numéro de page ou fichier récent";
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-label", "Commande à lancer");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "true");
  input.setAttribute("aria-controls", "palette-list");
  const list = document.createElement("ul");
  list.id = "palette-list";
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", "Commandes");
  const empty = document.createElement("p");
  empty.id = "palette-empty";
  empty.textContent = "Aucune commande ne correspond.";
  empty.hidden = true;
  box.append(input, list, empty);
  dialog.appendChild(box);
  document.body.appendChild(dialog);

  const fold = (s) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\s+/g, " ").trim();

  let commands = [];   // [{name, button}]
  let recents = [];    // [{path, name, folder}]
  let shown = [];      // [{name, hint, disabled, run}]
  let chosen = -1;
  let back = null;
  let backHome = null;   // the same control told by recents.js, when it is on the home screen

  function nameOf(b) {
    const raw = b.getAttribute("aria-label") || b.getAttribute("title") || b.textContent;
    // the shortcut written in the title stays out of the name: « Ouvrir (Ctrl+O) » -> « Ouvrir »
    return raw.replace(/\s*\((Ctrl|Échap|Maj)[^)]*\)\s*$/, "").replace(/\s+/g, " ").trim();
  }

  function readCommands() {
    const seen = new Set();
    const out = [];
    const add = (b) => {
      if (!b || seen.has(b.id)) return;
      const name = nameOf(b);
      if (!name) return;
      seen.add(b.id);
      out.push({ name, button: b });
    };
    BAR.forEach((id) => add($(id)));
    document.querySelectorAll('button.cmd[id^="tool-"]').forEach(add);
    return out;
  }

  async function readRecents() {
    recents = [];
    try {
      const reply = await Editor.api("/api/recents", { quiet: true, background: true });
      const items = reply && Array.isArray(reply.recents) ? reply.recents : [];
      recents = items.filter((r) => r && typeof r.path === "string" && r.path && !r.missing)
        .map((r) => ({ path: r.path, name: typeof r.name === "string" && r.name ? r.name : r.path.split(/[\\/]/).pop(),
                       folder: typeof r.folder === "string" ? r.folder : "" }));
    } catch (e) {
      recents = [];
    }
    if (dialog.open) render();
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

  function render() {
    const q = fold(input.value);
    shown = [];
    if (/^\d+$/.test(q)) {
      const n = Number(q);
      const doc = Editor.state.doc;
      const ok = !!doc && n >= 1 && n <= doc.page_count;
      shown.push({
        // the digits typed, never Number(q) written back: from 10^21 on it reads « 1e+21 » (B07)
        name: "Aller à la page " + q.replace(/^0+(?=\d)/, ""),
        hint: !doc ? "aucun document ouvert" : ok ? "" : "le document a " + doc.page_count + (doc.page_count > 1 ? " pages" : " page"),
        disabled: !ok, run: () => goTo(n),
      });
    }
    for (const c of commands) {
      if (q && !fold(c.name).includes(q)) continue;
      shown.push({ name: c.name, hint: "", disabled: unavailable(c.button), run: () => runCommand(c.button) });
    }
    // a number is also a name: the recent files named by its digits are proposed too
    if (q) {
      for (const r of recents) {
        if (!fold(r.name).includes(q)) continue;
        shown.push({ name: "Ouvrir " + r.name, hint: r.folder, disabled: false, run: () => openRecent(r.path) });
      }
    }
    shown = shown.slice(0, MAX_SHOWN);
    list.replaceChildren();
    shown.forEach((s, i) => {
      const li = document.createElement("li");
      li.id = "palette-opt-" + i;
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", "false");
      if (s.disabled) li.setAttribute("aria-disabled", "true");
      li.append(document.createTextNode(s.name));
      if (s.hint) {
        const small = document.createElement("small");
        small.textContent = s.hint;
        li.appendChild(small);
      }
      li.addEventListener("mousedown", (e) => e.preventDefault());
      li.addEventListener("click", () => { choose(i); launch(); });
      list.appendChild(li);
    });
    empty.hidden = shown.length > 0;
    const first = shown.findIndex((s) => !s.disabled);
    choose(first >= 0 ? first : shown.length ? 0 : -1);
  }

  function choose(i) {
    const old = list.children[chosen];
    if (old) old.setAttribute("aria-selected", "false");
    chosen = i;
    const li = list.children[i];
    if (li) {
      li.setAttribute("aria-selected", "true");
      input.setAttribute("aria-activedescendant", li.id);
      li.scrollIntoView({ block: "nearest" });
    } else input.removeAttribute("aria-activedescendant");
  }

  function launch() {
    const s = shown[chosen];
    if (!s || s.disabled) return;
    back = null;   // the command takes the focus where it wants
    dialog.close();
    s.run();
  }

  function openPalette() {
    if (dialog.open) return;
    const at = document.activeElement;
    back = at && at !== document.body ? at : null;
    backHome = Editor.recents && Editor.recents.focusNow ? Editor.recents.focusNow() : null;
    commands = readCommands();
    input.value = "";
    dialog.showModal();
    render();
    input.focus();
    readRecents();
  }

  // The focus goes back to the control that had it. A control of the home screen drawn anew
  // meanwhile (its readings of the list, B19 of step 47, B05 of step 55) is found again by
  // recents.js, which knows its rows and falls back on a quiet place of the home screen; any other
  // one is found again by its id.
  dialog.addEventListener("close", () => {
    let to = back;
    const home = backHome;
    back = backHome = null;
    if (to && !to.isConnected && home) return Editor.recents.focusBack(home);
    if (to && !to.isConnected && to.id) to = document.getElementById(to.id);
    if (to && to.isConnected && typeof to.focus === "function") to.focus();
  });

  input.addEventListener("input", render);
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!shown.length) return;
      const d = e.key === "ArrowDown" ? 1 : -1;
      choose(chosen < 0 ? 0 : (chosen + d + shown.length) % shown.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      launch();
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      dialog.close();
    }
  });

  function keepsKeys(e) {
    if (e.defaultPrevented || e.isComposing) return true;
    if (document.querySelector("dialog[open]")) return true;
    const t = e.target;
    return !!(t && t.tagName && (t.tagName === "TEXTAREA" || t.isContentEditable));
  }

  document.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== "k") return;
    if (dialog.open) { e.preventDefault(); return; }
    if (keepsKeys(e)) return;
    e.preventDefault();
    openPalette();
  });
})();
