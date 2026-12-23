/*
 * aides_visuelles.js: show or hide the visual aids laid over the page (step 82).
 *
 * The aids are three marks of the editor that the PDF does not hold: the icons of the tables to
 * copy (tableaux.js, step 74), the frames and the badge « fx » of the fields of a calculation
 * (javascript.js, step 69) and the tint of the fields of a form (formulaire.js: the blue background
 * and border of a field and of a signature field « Signer ici » (B01), the grey of a read only one; a
 * push button keeps its grey, the mark of a button that does nothing). Hidden, a field keeps a white background, so
 * it still covers the appearance the page image prints under it; its value, its focus, the mark of
 * a required field and the field aimed at stay as they are.
 *
 * Two settings of options.js (GET and PUT /api/options/reglages, kept in options.json between two
 * launches): aides_visuelles, the option « Aides visuelles sur la page » of « Options », and
 * aides_affichees, the button #btn-aides of the zoom bar. The aids show when both are true; when
 * the option is off the button is not shown. The state is the attribute data-aides of <html>
 * ("on" or "off"), read by the style below only: nothing is redrawn, written or sent, so the PDF,
 * a calculation, the typing in a field, the save and the print (made of the images of the server)
 * stay the same.
 *
 * This script loads before options.js (the scripts load in the order of their names): it reads
 * Editor.reglage at each event "editor-reglages", the defaults (aids shown) until then.
 */
(function () {
  "use strict";

  const root = document.documentElement;

  const style = document.createElement("style");
  style.textContent = `
html[data-aides=off] .tab-layer{display:none!important}
html[data-aides=off] #form-layer .e69-input:not(:focus):not(:focus-within):not(.e46-on),
html[data-aides=off] #form-layer .e69-result:not(:focus):not(:focus-within):not(.e46-on){outline:none}
html[data-aides=off] #form-layer .e69-fx{display:none}
html[data-aides=off] .e08f-layer{--form-bg:#fff;--form-box:transparent;--form-line:transparent;--form-ro-bg:#fff;--form-ro-box:transparent;--form-ro-line:transparent;--form-sig-bg:#fff}
html[data-aides=off] #form-layer .e69-lit:not(.e46-on){background:var(--form-bg)}
html[data-aides=off] #form-layer .e69-lit.e08f-readonly:not(.e46-on){background:var(--form-ro-bg)}
#btn-aides .e82-off{display:none}
#btn-aides[aria-pressed=false] .e82-on{display:none}
#btn-aides[aria-pressed=false] .e82-off{display:block}
`;
  document.head.appendChild(style);

  const SHOW = "Afficher les aides visuelles (tableaux, champs de calcul, teinte des champs)";
  const HIDE = "Masquer les aides visuelles (tableaux, champs de calcul, teinte des champs)";
  const EYE = '<path d="M2 12s3.600-7 10-7 10 7 10 7-3.600 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>';

  const button = document.createElement("button");
  button.type = "button";
  button.id = "btn-aides";
  button.className = "zb";
  button.setAttribute("aria-label", "Aides visuelles");
  button.innerHTML =
    '<svg class="ic e82-on" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor"' +
    ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + EYE + "</svg>" +
    '<svg class="ic e82-off" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor"' +
    ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + EYE + '<path d="M3 3l18 18"/></svg>';
  const reset = document.getElementById("btn-zoom-reset");
  if (reset && reset.parentNode) reset.after(button);
  else {
    const pill = document.getElementById("zoom-pill");
    if (pill) pill.appendChild(button);
  }

  const read = (key) => !Editor.reglage || Editor.reglage(key) !== false;

  function apply() {
    const allowed = read("aides_visuelles");
    const shown = allowed && read("aides_affichees");
    const value = shown ? "on" : "off";
    if (root.dataset.aides !== value) root.dataset.aides = value;
    button.hidden = !allowed;
    button.setAttribute("aria-pressed", shown ? "true" : "false");
    button.title = shown ? HIDE : SHOW;
  }

  button.addEventListener("click", () => {
    if (!read("aides_visuelles")) return;
    const want = !read("aides_affichees");
    if (Editor.setReglages) Editor.setReglages({ aides_affichees: want });
    apply();
  });

  window.addEventListener("editor-reglages", apply);
  apply();

  Editor.aidesVisuelles = { shown: () => root.dataset.aides !== "off" };
})();
