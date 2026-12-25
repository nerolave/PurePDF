/* « Enregistrer » of the top bar: one button and its menu (decision of the human, 2026-12-10).
 *
 * The bar showed three buttons for one use: « Enregistrer », « Enregistrer sous » and « Enregistrer
 * une copie ». The human chose a single button « Enregistrer » that opens a menu of two entries,
 * « Enregistrer » and « Enregistrer sous… », without the copy (secours.js no longer puts it in the
 * bar). The two entries are the buttons of before, #btn-save and #btn-save-as, moved into the menu:
 * core.js keeps their clicks, their state (disabled) and Ctrl+S, Ctrl+Maj+S, which stay direct.
 *
 * The button #btn-save-menu is disabled when both entries are. A click, Entrée, Espace or Flèche
 * bas opens the menu on its first entry enabled; the arrows move, Échap closes and gives the focus
 * back to the button, Tab, a click elsewhere or a choice close it.
 *
 * Under a line, « Enregistrer une copie allégée… » and « Enregistrer une copie protégée… » (asked by
 * the human, 2026-12-23): the copies of « Partager » written in a folder (partage.js).
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const save = document.getElementById("btn-save");
  const saveAs = document.getElementById("btn-save-as");
  if (!Editor || !save || !saveAs) return;

  const SVG_NS = "http://www.w3.org/2000/svg";
  function svgIcon(name) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "ic");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }

  const button = document.createElement("button");
  button.type = "button";
  button.id = "btn-save-menu";
  button.className = "tb";
  button.title = "Enregistrer (Ctrl+S) ou Enregistrer sous (Ctrl+Maj+S)";
  button.setAttribute("aria-haspopup", "menu");
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-controls", "save-menu");
  const chevron = svgIcon("chev");
  chevron.classList.add("save-chev");
  button.append(svgIcon("save"), document.createTextNode("Enregistrer"), chevron);
  // the dot of the changes not saved (core.js) stays in sight, on the button of the bar
  const dot = document.getElementById("save-dot");
  if (dot) button.appendChild(dot);
  save.before(button);

  const menu = document.createElement("div");
  menu.id = "save-menu";
  menu.className = "menu";
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", "Enregistrer");
  menu.hidden = true;
  document.body.appendChild(menu);

  // the two buttons of before become the entries; the key shown is not read (their title says it)
  for (const [item, label, keys, shortcut] of [[save, "Enregistrer", "Ctrl+S", "Control+S"],
    [saveAs, "Enregistrer sous…", "Ctrl+Maj+S", "Control+Shift+S"]]) {
    item.classList.remove("tb", "icon");
    item.setAttribute("role", "menuitem");
    item.tabIndex = -1;
    item.replaceChildren(svgIcon(item === save ? "save" : "saveas"), document.createTextNode(label));
    const kbd = document.createElement("kbd");
    kbd.textContent = keys;
    kbd.setAttribute("aria-hidden", "true");
    item.appendChild(kbd);
    item.setAttribute("aria-keyshortcuts", shortcut);
    item.addEventListener("click", () => close(false));
    menu.appendChild(item);
  }

  const line = document.createElement("hr");
  line.setAttribute("role", "separator");
  menu.appendChild(line);
  const extras = [["btn-save-light", "image", "Enregistrer une copie allégée…", "allegee"],
    ["btn-save-locked", "lock", "Enregistrer une copie protégée…", "protegee"],
    ["btn-save-biffed", "redact", "Enregistrer une copie biffée…", "biffee"] /* step 92, biffage.js */,
    ["btn-save-back", "undo", "Retour à l'original…", "retour"] /* step 93, retour.js */].map(([id, icon, label, kind]) => {
    const item = document.createElement("button");
    item.type = "button";
    item.id = id;
    item.title = label.replace("…", "");
    item.setAttribute("role", "menuitem");
    item.tabIndex = -1;
    item.disabled = saveAs.disabled;
    item.append(svgIcon(icon), document.createTextNode(label));
    item.addEventListener("click", () => { close(false); if (kind === "biffee") Editor.biffer(); else if (kind === "retour") Editor.retour(); else Editor.saveKind(kind); });
    menu.appendChild(item);
    return item;
  });

  const style = document.createElement("style");
  style.id = "save-menu-style";
  style.textContent = "#btn-save-menu .save-chev{width:14px;height:14px;margin-left:2px;opacity:.75}" +
    "#save-menu hr{border:0;border-top:1px solid var(--line);margin:5px 4px}#save-menu{min-width:240px}#save-menu button:disabled{opacity:.45;background:none;color:inherit}";
  document.head.appendChild(style);

  const items = () => [save, saveAs, ...extras].filter((b) => !b.disabled);

  function place() {
    const r = button.getBoundingClientRect();
    menu.style.left = Math.max(4, Math.min(r.left, window.innerWidth - menu.offsetWidth - 4)) + "px";
    menu.style.top = (r.bottom + 4) + "px";
  }

  function open(focusFirst) {
    if (button.disabled || !menu.hidden) return;
    menu.hidden = false;
    button.setAttribute("aria-expanded", "true");
    place();
    const first = items()[0];
    if (focusFirst && first) first.focus({ preventScroll: true });
  }

  function close(refocus) {
    if (menu.hidden) return;
    menu.hidden = true;
    button.setAttribute("aria-expanded", "false");
    if (refocus) button.focus({ preventScroll: true });
  }

  button.addEventListener("click", () => (menu.hidden ? open(false) : close(false)));
  button.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || ((e.key === "Enter" || e.key === " ") && menu.hidden)) {
      e.preventDefault();
      open(true);
    } else if (e.key === "Escape" && !menu.hidden) {
      e.preventDefault();
      e.stopPropagation();
      close(true);
    }
  });
  menu.addEventListener("keydown", (e) => {
    const list = items();
    const at = list.indexOf(document.activeElement);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const step = e.key === "ArrowDown" ? 1 : -1;
      const next = list[(at + step + list.length) % list.length];
      if (next) next.focus({ preventScroll: true });
    } else if (e.key === "Home" || e.key === "End") {
      e.preventDefault();
      const next = e.key === "Home" ? list[0] : list[list.length - 1];
      if (next) next.focus({ preventScroll: true });
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close(true);
    } else if (e.key === "Tab") {
      close(true);
    }
  });
  document.addEventListener("pointerdown", (e) => {
    if (!menu.hidden && !menu.contains(e.target) && !button.contains(e.target)) close(false);
  }, true);
  // core.js sends a resize of its own when the page area moves, just after an opening too: the menu stays
  window.addEventListener("resize", (e) => { if (e.isTrusted) close(false); else if (!menu.hidden) place(); });
  window.addEventListener("blur", () => close(false));

  // the button follows its entries: disabled when neither can be chosen
  function mark() {
    button.disabled = save.disabled && saveAs.disabled;
    // a pasted text goes back to its original without a document: the palette offers it always (step 93)
    for (const item of extras) item.disabled = saveAs.disabled && item.id !== "btn-save-back";
    if (button.disabled) close(false);
  }
  new MutationObserver(mark).observe(save, { attributes: true, attributeFilter: ["disabled"] });
  new MutationObserver(mark).observe(saveAs, { attributes: true, attributeFilter: ["disabled"] });
  Editor.on("change", mark);
  mark();
})();
