/* volets.js: the two panes fold against the edges of the window (step 67, points 1, 2, 3, 6).
 *
 * Left: an arrow #volet-gauche-replier at the right end of the head of the pane (« Pages »,
 * « Signets ») folds it against the left edge (Editor.navPane of liens.js, the same fold as the
 * button #e38-toggle of the zoom pill); the page takes the width set free. Right: the button
 * « Fermer le panneau » of the head of each task and view (core.js) is the arrow that folds the
 * panel against the right edge, between the page and the rail; the button #btn-side of the rail is
 * gone. A pane folded leaves on its edge of the page area a narrow tab, #volet-gauche-languette or
 * #volet-droite-languette, with a tooltip, that opens it again; both are buttons, reached by Tab
 * and pressed by Entrée.
 *
 * The state of each pane (open or folded) is kept by PUT /api/fenetre/volets (app/routes/fenetre.py)
 * at each change and read at the start of the page: the next launch opens them as they were left.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const $ = (id) => document.getElementById(id);
  const frame = $("app-frame");
  const stage = $("stage");
  const nav = document.querySelector("nav.thumbs");
  const head = nav ? nav.querySelector(".thumbs-h") : null;
  if (!Editor || !frame || !stage) return;

  const SVG_NS = "http://www.w3.org/2000/svg";
  function chevron(towards) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", towards === "left" ? "M14.5 6l-6 6 6 6" : "M9.5 6l6 6-6 6");
    svg.appendChild(path);
    return svg;
  }

  function button(id, label, towards, className) {
    const b = document.createElement("button");
    b.type = "button";
    b.id = id;
    b.className = className;
    b.title = label;
    b.setAttribute("aria-label", label);
    b.appendChild(chevron(towards));
    return b;
  }

  const style = document.createElement("style");
  style.id = "volets-style";
  style.textContent = `
.volet-fleche{flex:none;width:24px;height:24px;min-height:0;padding:0;margin-left:auto;display:inline-flex;align-items:center;justify-content:center;border-radius:var(--r);background:none;box-shadow:none;color:var(--muted)}
.volet-fleche:hover{background:var(--chrome-2);color:var(--text)}
.volet-fleche:focus-visible, .volet-languette:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.volet-fleche svg, .volet-languette svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.thumbs-h:has(.volet-fleche){gap:6px}
.volet-languette{position:absolute;top:50%;z-index:8;width:16px;height:64px;min-height:0;padding:0;margin-top:-32px;display:none;align-items:center;justify-content:center;background:var(--float);box-shadow:var(--float-shadow);color:var(--muted)}
.volet-languette:hover{color:var(--accent)}
#volet-gauche-languette{left:0;border-radius:0 var(--r) var(--r) 0}
#volet-droite-languette{right:0;border-radius:var(--r) 0 0 var(--r)}
#app-frame[data-e38-volet="masque"] #volet-gauche-languette{display:inline-flex}
#app-frame[data-volet="ferme"] #volet-droite-languette{display:inline-flex}
#side .panel-close .ic{transform:none}
@media print{.volet-languette, .volet-fleche{display:none !important}}
`;
  document.head.appendChild(style);

  // ---- left ------------------------------------------------------------------------------------

  const leftArrow = button("volet-gauche-replier", "Replier le volet de gauche", "left", "volet-fleche");
  const leftTab = button("volet-gauche-languette", "Rouvrir le volet de gauche", "right", "volet-languette");
  const navPane = () => Editor.navPane;
  if (nav) {
    if (!nav.id) nav.id = "e38-volet";
    leftArrow.setAttribute("aria-controls", nav.id);
    leftTab.setAttribute("aria-controls", nav.id);
  }
  if (head && navPane()) head.appendChild(leftArrow);
  if (navPane()) stage.appendChild(leftTab);
  leftArrow.addEventListener("click", () => {
    navPane().set(false);
    leftTab.focus();
  });
  leftTab.addEventListener("click", () => {
    navPane().set(true);
    leftArrow.focus();
  });

  // ---- right -----------------------------------------------------------------------------------

  const rightTab = button("volet-droite-languette", "Rouvrir le panneau", "left", "volet-languette");
  rightTab.setAttribute("aria-controls", "side");
  stage.appendChild(rightTab);
  rightTab.addEventListener("click", () => {
    Editor.setPanelOpen(true);
    const arrow = [...document.querySelectorAll("#side .panel-close")].find((b) => b.getClientRects().length);
    if (arrow) arrow.focus();
  });

  // ---- kept between launches -------------------------------------------------------------------

  const state = () => ({
    gauche: frame.dataset.e38Volet === "masque" ? "replie" : "ouvert",
    droite: frame.dataset.volet === "ferme" ? "replie" : "ouvert",
  });
  let kept = null;        // the state the store holds, once read
  let timer = 0;

  function mark() {
    const now = state();
    leftTab.setAttribute("aria-expanded", now.gauche === "ouvert" ? "true" : "false");
    rightTab.setAttribute("aria-expanded", now.droite === "ouvert" ? "true" : "false");
    if (!kept || (now.gauche === kept.gauche && now.droite === kept.droite)) return;
    clearTimeout(timer);
    timer = setTimeout(() => {
      const send = state();
      if (send.gauche === kept.gauche && send.droite === kept.droite) return;
      kept = send;
      Editor.api("/api/fenetre/volets", { method: "PUT", json: send, quiet: true, background: true })
        .catch((e) => console.error(e));
    }, 250);
  }
  new MutationObserver(mark).observe(frame, { attributes: true, attributeFilter: ["data-volet", "data-e38-volet"] });
  mark();

  Editor.api("/api/fenetre", { quiet: true, background: true }).then((answer) => {
    const panes = (answer && answer.volets) || {};
    if (panes.gauche === "replie" && navPane()) navPane().set(false);
    if (panes.droite === "replie") Editor.setPanelOpen(false);
    kept = { gauche: panes.gauche === "replie" ? "replie" : "ouvert",
             droite: panes.droite === "replie" ? "replie" : "ouvert" };
    mark();  // a change made while the store was read is kept now
  }, (e) => {
    console.error(e);
    kept = state();
  });
})();
