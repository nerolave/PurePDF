/*
 * vue_commentaires.js: the comments at hand in the bar of the bottom (step 99-notes, asked by the user
 * on 2026-12-25: « la même facilité d'accès qu'en mode présentation »).
 *
 * After the number of the page: highlight (and its colour), strike out, comment, the comments beside
 * the page, « Présentation ». The drawings are those of the bar of « Présentation », copied from it, so
 * that a command keeps one look; the commands are those of annoter.js, presentation_marges.js and
 * presentation.js: this file only shows their state (events « editor-annoter-armed », « editor-marges »,
 * « editor-annotations »).
 *
 * The widths at which the bar gives up its words, then wraps, are in app.css (.zoom).
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const pill = document.getElementById("zoom-pill");
  const cards = Editor && Editor.presentation && Editor.presentation.margins;
  if (!pill || !cards || !Editor.annoter) return;

  const group = document.createElement("div");
  group.className = "zoom-notes";
  group.setAttribute("role", "group");
  group.setAttribute("aria-label", "Commentaires");
  const line = document.createElement("span");
  line.className = "vsep";
  line.setAttribute("aria-hidden", "true");
  pill.append(line, group);

  const drawing = (act) => document.querySelector('#e89-bar [data-act="' + act + '"]').innerHTML;
  function add(id, name, title, inner, run) {
    const b = document.createElement("button");
    b.type = "button";
    b.id = id;
    b.className = "zb";
    b.title = title;
    b.setAttribute("aria-label", name);
    if (typeof inner === "string") b.innerHTML = inner; else b.append(inner);   // drawings of the editor only
    b.addEventListener("click", run);
    b.disabled = true;
    group.appendChild(b);
    return b;
  }

  const tools = {};
  const tool = (key, id, name, act, letter) => {
    tools[key] = add(id, name, name + " (Ctrl+Maj+" + letter + ")", drawing(act), (e) => Editor.annoter.start(key, e.detail === 0));
    tools[key].setAttribute("aria-keyshortcuts", "Control+Shift+" + letter);
  };
  tool("highlight", "btn-notes-highlight", "Surligner", "highlight", "H");
  const color = add("btn-notes-color", "Couleur du surligneur", "Couleur du surligneur", Editor.icon("chev"), () => {
    const r = tools.highlight.getBoundingClientRect();
    Editor.annoter.toneMenu(r.left, r.top - 8, true);
  });
  color.setAttribute("aria-haspopup", "menu");
  tool("strike", "btn-notes-strike", "Raturer", "strike", "X");
  tool("comment", "btn-notes-comment", "Commenter", "comment", "M");
  const notes = add("btn-notes-show", "Afficher les commentaires", "Afficher les commentaires", drawing("notes"), () => {
    const on = !cards.wanted();
    cards.want(on);
    if (on && !cards.count()) Editor.notify("info", "Aucun commentaire pour l'instant\u00a0: les prochains s'afficheront à côté de la page.");
  });
  const show = add("btn-notes-present", "Présentation", "Présentation (F5)", Editor.icon("present"), () => Editor.presentation.enter());
  show.setAttribute("aria-keyshortcuts", "F5");

  const badge = notes.querySelector(".marge-count");
  function sync() {
    const open = !!Editor.state.doc, armed = Editor.annoter.armed();
    for (const b of group.children) b.disabled = !open;
    for (const [key, b] of Object.entries(tools)) b.setAttribute("aria-pressed", String(armed === key));
    tools.highlight.dataset.tone = color.dataset.tone = Editor.annoter.tone();
    if (Editor.presentation.active()) return;   // its own bar tells the state of the mode
    const on = cards.wanted(), n = open ? cards.count() : 0;
    notes.setAttribute("aria-pressed", String(open && on));
    notes.title = (on ? "Cacher" : "Afficher") + " les commentaires";
    badge.hidden = !n;
    badge.textContent = n > 99 ? "99+" : String(n);
  }
  for (const type of ["editor-annoter-armed", "editor-marges", "editor-annotations"]) window.addEventListener(type, sync);
  Editor.on("change", sync);
  Editor.on("open", sync);
  sync();
})();
