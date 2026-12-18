/*
 * barre_corriger.js: the button « Corriger » of the top bar, next to « Sélectionner ».
 *
 * Request of the human, 2026-11-26: a pencil next to « Sélectionner » to edit the text at once,
 * without going to the task « Corriger » to choose « Modifier le paragraphe »; its default is
 * « Modifier le paragraphe ». A click opens the task « Corriger » (its other ways, « Modifier la
 * ligne », « Corriger le texte », stay one click away in the panel) and turns « Modifier le
 * paragraphe » on. The button is pressed while one of the tools that edit the existing text is in
 * use; a click on it then leaves that tool, as a second click on the tool itself does.
 *
 * The button is added by this script, after #btn-select, so that index.html stays as it is.
 * The tools are those of richtext.js and textedit.js, reached by their buttons: their questions
 * (a text not yet validated, a page still scanned) are asked as from the panel.
 */
(function () {
  "use strict";

  const select = document.getElementById("btn-select");
  if (!select || !window.Editor) return;

  const DEFAULT_TOOL = "tool-richtext-paragraph";
  const EDIT_TOOLS = ["tool-richtext-paragraph", "tool-richtext-line", "tool-textedit"];

  const button = document.createElement("button");
  button.type = "button";
  button.id = "btn-correct";
  button.className = "tb";
  button.title = "Corriger le texte\u00a0: cliquez sur un paragraphe ou un titre pour le modifier comme dans un traitement de texte";
  button.setAttribute("aria-pressed", "false");
  button.hidden = true;
  button.append(Editor.icon("pencil"), document.createTextNode("Corriger"));
  select.after(button);

  function inUse() {
    for (const id of EDIT_TOOLS) {
      const b = document.getElementById(id);
      if (b && b.getAttribute("aria-pressed") === "true") return b;
    }
    return null;
  }

  function sync() {
    // written only when they change: a write of the same value is a mutation too, which would
    // call this function again without end (the observer below)
    const hidden = !Editor.state.doc;
    if (button.hidden !== hidden) button.hidden = hidden;
    const pressed = inUse() ? "true" : "false";
    if (button.getAttribute("aria-pressed") !== pressed) button.setAttribute("aria-pressed", pressed);
  }

  button.addEventListener("click", () => {
    if (!Editor.state.doc) return;
    const on = inUse();
    if (on) { on.click(); return; }  // leave the tool, its own way (its question if a text waits)
    const tool = document.getElementById(DEFAULT_TOOL);
    if (!tool) return;
    Editor.openTask("corriger");
    tool.click();
  });

  Editor.on("change", sync);
  new MutationObserver(sync).observe(document.body,
    { subtree: true, attributes: true, attributeFilter: ["aria-pressed"] });
  sync();
})();
