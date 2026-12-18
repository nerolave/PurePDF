/*
 * javascript.js: step 68, the JavaScript of a PDF, analysed, allowed on demand.
 *
 * At every revision of the document shown, GET /api/javascript (app/routes/javascript.py) gives
 * the scripts of the file read without running them, their count by class, the choice of this
 * opening (allowed or blocked) and what the scripts said since (messages).
 *
 * The banner #js-banner, at the top of the document (after the banner of a signed PDF), shows
 * while the file has JavaScript and stays blocked, until « Laisser bloqué », which holds for the
 * set of scripts analysed then (a page moved or deleted adds none) and so does a block chosen at
 * the lock: an allowing forgets it, and a script not in that set (pages inserted, replaced,
 * merged) shows the banner again, told in « Messages »: the count by class (« Ce PDF contient 9 calculs automatiques, rien qui sorte du
 * fichier. ») and three buttons, « Activer les calculs », « Détails », « Laisser bloqué ». A file
 * with a script of output or a suspect one gets the red banner (.js-danger), without the button of
 * activation: it is allowed from « Détails » only (POST with confirm). It replaces the warning of
 * step 08; a short warning line in « Messages » still says, once per opening, that the JavaScript
 * stays blocked; then, without the user's choice, a JavaScript allowed and blocked again is told
 * as such (BLOCKED_AGAIN), and other scripts that come in while it was blocked are told apart
 * (MORE_BLOCKED), which never says the calculations were made.
 *
 * « Détails » is a view of the panel (Editor.showPanelView): each script with its class, its
 * trigger, its field and page, the reason of its class and its first lines, never run.
 *
 * The lock: window.EditorJavascript.section() gives the section « JavaScript » of the task
 * « Protection » (protection.js): a button « JavaScript bloqué » or « JavaScript autorisé », with a
 * closed or open lock, that toggles the choice (a red file opens « Détails » instead).
 *
 * The messages of the scripts go to « Messages »: an alert as « Message du PDF », an output refused
 * and the reason, an error of a script.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  let state = null;          // the last reply of GET /api/javascript
  let readFor = null;        // the revision read
  let ticket = 0;
  // A « Laisser bloqué », or a block chosen at the lock, holds for the scripts analysed at that
  // moment only: open_id -> set of their keys. An allowing forgets it, and a script out of the set
  // shows the banner again; fewer scripts (a page deleted) or the same ones moved do not.
  const dismissed = new Map();
  const warned = new Map();      // open_id -> set of the keys of the scripts told in « Messages »
  const reblocked = new Set();   // step 69 (B18): the openings allowed, then blocked by a change of content
  const locks = new Set();       // the buttons of the lock drawn by protection.js
  let details = null;            // the view « Détails » in place

  const WARNING = "Ce PDF contient du JavaScript : il reste bloqué tant que vous ne l'activez pas "
    + "(bandeau en haut du document, ou « Protection »).";
  const BLOCKED_AGAIN = "Le contenu du PDF a changé : son JavaScript est de nouveau bloqué et les calculs "
    + "ne se font plus tant que vous ne l'activez pas (bandeau en haut du document, ou « Protection »).";
  // other scripts came in while the JavaScript was blocked, never allowed just before
  const MORE_BLOCKED = "Le contenu du PDF a changé\u00a0: le JavaScript ajouté reste bloqué, comme le "
    + "reste, tant que vous ne l'activez pas (bandeau en haut du document, ou « Protection »).";
  // step 69 (B02, B03): said by the route as javascript_stray (app/routes/javascript.py)
  const STRAY = "Ce PDF cache un script dans une action qui n'est pas de type JavaScript : "
    + "PurePDF n'active pas son JavaScript. Les calculs usuels se font quand même.";
  const CLASS_NAMES = { calculation: "Calcul", interaction: "Affichage", output: "Sortie", suspect: "Suspect" };

  // the open lock, drawn next to the closed one of the sprite
  (function addOpenLock() {
    const sprite = document.querySelector("svg symbol#i-lock");
    if (!sprite || document.getElementById("i-unlock")) return;
    const symbol = document.createElementNS("http://www.w3.org/2000/svg", "symbol");
    symbol.id = "i-unlock";
    symbol.setAttribute("viewBox", "0 0 24 24");
    symbol.innerHTML = '<rect x="5" y="10.500" width="14" height="10" rx="2.200"/>'
      + '<path d="M8.500 10.500V8a3.500 3.500 0 0 1 6.800-1.200"/><path d="M12 14.500v2"/>';
    sprite.parentNode.appendChild(symbol);
  })();

  const style = document.createElement("style");
  style.textContent = [
    "#js-banner{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px}",
    "#js-banner .js-text{flex:1 1 300px;min-width:0}",
    "#js-banner .js-actions{display:flex;gap:8px;flex:none}",
    "#js-banner.js-danger{background:color-mix(in srgb,var(--danger) 14%,var(--bg));color:var(--danger)}",
    ".js-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:10px}",
    ".js-item{border:1px solid var(--line);border-radius:var(--r);padding:8px 10px}",
    ".js-item .js-class{font-weight:700}",
    ".js-item.js-output .js-class,.js-item.js-suspect .js-class{color:var(--danger)}",
    ".js-item p{margin:4px 0}",
    ".js-item pre{margin:6px 0 0;padding:6px;max-height:9em;overflow:auto;white-space:pre-wrap;word-break:break-all;"
      + "font-size:11px;background:var(--chrome);border-radius:4px}",
    ".js-lock{display:flex;align-items:center;gap:8px}",
    ".js-lock .ic{width:18px;height:18px}",
    // step 69: a script shown in its page (point 7), the button of the details (point 6)
    ".js-item[role=button]{cursor:pointer}",
    ".js-item[role=button]:hover{border-color:var(--accent)}",
    ".js-item.js-on{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}",
    ".js-item .js-noplace{color:var(--muted, inherit);font-style:italic}",
    ".js-lock-section #protection-javascript-details{margin-top:6px}",
    ".js-mark-layer{grid-area:1/1;position:relative;width:100%;height:100%;pointer-events:none;z-index:6}",
    ".js-mark{position:absolute;left:calc(var(--x) * var(--page-zoom, 1) * 1px - 3px);"
      + "top:calc(var(--y) * var(--page-zoom, 1) * 1px - 3px);width:calc(var(--w) * var(--page-zoom, 1) * 1px + 6px);"
      + "height:calc(var(--h) * var(--page-zoom, 1) * 1px + 6px);box-sizing:border-box;border:3px solid var(--accent);"
      + "border-radius:4px;background:color-mix(in srgb,var(--accent) 18%,transparent)}",
    // step 69, point 8: the frames of the fields of a calculation (colours of the mock-up validated
    // by the human); the focus keeps its own outline
    "#form-layer .e69-input:not(:focus):not(:focus-within):not(.e46-on){outline:2px dashed #378ADD;outline-offset:0}",
    "#form-layer .e69-result:not(:focus):not(:focus-within):not(.e46-on){outline:2px solid #3B6D11;outline-offset:0}",
    "#form-layer .e69-lit, #form-layer .e69-lit.e08f-readonly{background:#EAF3DE}",
    "#form-layer .e69-fx{position:absolute;left:var(--l);top:var(--t);transform:translate(-75%,-50%);z-index:4;"
      + "pointer-events:none;padding:0 3px;border-radius:3px;background:#3B6D11;color:#fff;"
      + "font:italic bold 9px/12px system-ui,sans-serif}",
  ].join("\n");
  document.head.appendChild(style);

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function button(text, cls, onClick, id) {
    const b = el("button", "btn sm" + (cls ? " " + cls : ""), text);
    b.type = "button";
    if (id) b.id = id;
    b.addEventListener("click", onClick);
    return b;
  }

  // step 69: a no-break space between the thousands (docs/charte-redaction.md)
  function num(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, " "); }
  function plural(n, one, many) { return num(n) + " " + (n > 1 ? many : one); }

  // « 9 calculs automatiques », « 1 script d'affichage »... joined by commas and « et »
  function parts(counts) {
    const out = [];
    if (counts.calculation) out.push(plural(counts.calculation, "calcul automatique", "calculs automatiques"));
    if (counts.interaction) out.push(plural(counts.interaction, "script d'affichage (message, impression, page)",
      "scripts d'affichage (message, impression, page)"));
    if (counts.output) out.push(plural(counts.output, "script qui peut faire sortir des données du fichier",
      "scripts qui peuvent faire sortir des données du fichier"));
    if (counts.suspect) out.push(plural(counts.suspect, "script suspect", "scripts suspects"));
    if (out.length < 2) return out.join("");
    return out.slice(0, -1).join(", ") + " et " + out[out.length - 1];
  }

  // the scripts the reply analysed, one key each, without their page nor their order: a page
  // moved or inserted before them changes no key
  function scriptKeys(s) {
    if (!s || !s.javascript) return [];
    return (s.scripts || []).map((x) => JSON.stringify([x.class, x.trigger, x.field, x.head]));
  }

  // whether every script of the reply is in the set (a page deleted removes scripts, adds none)
  function within(s, set) {
    return !!set && scriptKeys(s).every((k) => set.has(k));
  }

  function keepBlocked(s) {
    dismissed.set(s.open_id, new Set(scriptKeys(s)));
  }

  function sentence(s) {
    // step 69 (B18): allowed in this opening, then blocked by a change of content
    if (s.open_id && reblocked.has(s.open_id) && !s.allowed) {
      return "Le contenu du PDF a changé : son JavaScript est de nouveau bloqué et les calculs ne se font plus. "
        + (s.dangerous ? "Lisez les détails avant de l'activer." : "Activez-le si vous lui faites confiance.");
    }
    const what = parts(s.counts) || "du JavaScript";
    if (s.dangerous) return "Ce PDF contient " + what + ". Lisez les détails avant de l'activer.";
    return "Ce PDF contient " + what + ", rien qui sorte du fichier.";
  }

  // ---- the banner -------------------------------------------------------------------------

  let banner = null;
  function ensureBanner() {
    if (banner) return banner;
    banner = el("div", "banner");
    banner.id = "js-banner";
    banner.setAttribute("role", "region");
    banner.setAttribute("aria-label", "JavaScript du PDF");
    banner.hidden = true;
    const layout = $("layout");   // the banner of a signed PDF stays above it
    layout.parentNode.insertBefore(banner, layout);
    return banner;
  }

  function drawBanner() {
    const b = ensureBanner();
    const s = state;
    const show = !!(Editor.state.doc && s && s.javascript && !s.allowed
      && !within(s, dismissed.get(s.open_id)));
    if (!show) {
      b.hidden = true;
      b.replaceChildren();
      return;
    }
    b.classList.toggle("js-danger", !!s.dangerous);
    const icon = Editor.icon ? Editor.icon(s.dangerous ? "alert" : "lock") : null;
    const text = el("span", "js-text", sentence(s));
    text.id = "js-banner-text";
    const actions = el("div", "js-actions");
    if (!s.dangerous) actions.appendChild(button("Activer les calculs", "primary", () => choose(true, false), "js-activate"));
    actions.appendChild(button("Détails", "", openDetails, "js-details"));
    actions.appendChild(button("Laisser bloqué", "", () => {
      keepBlocked(s);
      drawBanner();
    }, "js-keep-blocked"));
    b.replaceChildren(...(icon ? [icon] : []), text, actions);
    b.hidden = false;
  }

  // ---- the lock of « Protection » -----------------------------------------------------------

  function drawLock(box) {
    const s = state;
    const on = !!(s && s.allowed);
    // a PDF without JavaScript shows no lock: the task keeps its own sections only
    if (!(s && s.javascript)) { box.hidden = true; box.replaceChildren(); return; }
    box.hidden = false;
    if (!box.firstChild) box.append(...box.parts);
    const b = box.querySelector("button.js-lock");
    b.replaceChildren(Editor.icon ? Editor.icon(on ? "unlock" : "lock") : "", document.createTextNode(on ? "JavaScript autorisé" : "JavaScript bloqué"));
    b.setAttribute("aria-pressed", on ? "true" : "false");
    b.disabled = !(s && s.javascript);
    const hint = box.querySelector(".js-lock-hint");
    hint.textContent = !s ? "Lecture du JavaScript…"
      : !s.javascript ? "Ce PDF n'a pas de JavaScript à exécuter."
        : on ? "Les scripts de ce PDF s'exécutent. Rien ne sort jamais du fichier. Cliquez pour les bloquer."
          // a red banner allows only from « Détails », which the click opens
          : sentence(s) + (s.dangerous ? " Cliquez pour ouvrir les détails." : " Cliquez pour l'autoriser.");
  }

  function section() {
    const box = el("section", "prot-section js-lock-section");
    const h = el("h3", "prot-title", "JavaScript");
    const b = el("button", "btn js-lock");
    b.type = "button";
    b.id = "protection-javascript";
    b.addEventListener("click", () => {
      if (!state || !state.javascript) return;
      if (state.allowed) choose(false, false);
      else if (state.dangerous) openDetails();
      else choose(true, false);
    });
    const hint = el("p", "js-lock-hint");
    // step 69, point 6: « Détails » at any time, banner closed, JavaScript allowed or blocked
    const more = button("Détails du JavaScript", "", () => { if (state && state.javascript) openDetails(); },
      "protection-javascript-details");
    box.parts = [h, b, hint, more];
    locks.add(box);
    drawLock(box);
    return box;
  }

  function drawLocks() {
    for (const box of [...locks]) {
      if (!box.isConnected) { locks.delete(box); continue; }
      drawLock(box);
    }
  }

  // ---- « Détails » ----------------------------------------------------------------------------

  function openDetails() {
    if (!state) return;
    const view = Editor.showPanelView({
      title: "JavaScript du PDF",
      hint: "Chaque script, lu sans être exécuté",
      onBack: () => { clearMark(); if (details === view) details = null; },
      render: (body, footer) => renderDetails(body, footer),
    });
    if (view) details = view;
  }

  function closeDetails() {
    clearMark();
    if (details) details.close();
  }

  // ---- step 69, point 7: where a script acts ----------------------------------------------------
  //
  // A click on a script of « Détails » shows its page and frames its field, button or link (the
  // rectangle the analysis gives, at zoom 1, on the displayed page) in a layer of the slot of the
  // page, outside the PDF: nothing is written. A script with no place (opening of the document,
  // action of a page) says so in its item. The frame goes at the next click (on the page, on
  // another script, on the same one) or when the view closes.

  let marked = null;   // {item, layer}

  function clearMark() {
    if (!marked) return;
    if (marked.layer) marked.layer.remove();
    if (marked.item) {
      marked.item.classList.remove("js-on");
      marked.item.setAttribute("aria-pressed", "false");
      const note = marked.item.querySelector(".js-noplace");
      if (note) note.remove();
    }
    const live = $("js-details-live");
    if (live) live.textContent = "";
    marked = null;
  }

  function slotOf(i) {
    return document.querySelector('#page-column > .page-slot[data-page="' + i + '"]');
  }

  function showPlace(script, item) {
    const again = marked && marked.item === item;
    clearMark();
    if (again) return;
    const pageNo = script.page ? script.page - 1 : -1;
    const slot = script.rect && pageNo >= 0 ? slotOf(pageNo) : null;
    if (!slot) {
      const where = script.page ? "page " + num(script.page) : "document";
      const text = !script.rect
        ? "Ce script n'agit pas à un endroit d'une page (" + script.trigger + ", " + where + ") : rien à montrer."
        : "La page de ce script n'est pas affichée : rien à montrer.";
      item.appendChild(el("p", "js-noplace", text));
      // step 70, B09: said to a screen reader too, by the polite region of the details
      const live = $("js-details-live");
      if (live) live.textContent = text;
      item.classList.add("js-on");
      item.setAttribute("aria-pressed", "true");
      marked = { item, layer: null };
      return;
    }
    const [x0, y0, x1, y1] = script.rect;
    const layer = el("div", "js-mark-layer");
    layer.setAttribute("aria-hidden", "true");
    const mark = el("span", "js-mark");
    mark.style.setProperty("--x", String(x0));
    mark.style.setProperty("--y", String(y0));
    mark.style.setProperty("--w", String(x1 - x0));
    mark.style.setProperty("--h", String(y1 - y0));
    layer.appendChild(mark);
    slot.insertBefore(layer, slot.firstChild);   // first: core.js keeps its image last (liens.js)
    item.classList.add("js-on");
    item.setAttribute("aria-pressed", "true");
    marked = { item, layer };
    const viewer = $("viewer");
    const z = Editor.state.zoom || 1;
    // the scroll alone brings the page on the screen: Editor.showAt to another page would end the
    // view « Détails » (mayLeaveView of core.js), and the frame with it
    viewer.scrollTop = Math.max(0, slot.offsetTop + ((y0 + y1) / 2) * z - viewer.clientHeight / 2);
    // B07: a page wider than the view (a strong zoom) is scrolled across too, the place centred
    if (viewer.scrollWidth > viewer.clientWidth) {
      viewer.scrollLeft = Math.max(0, slot.offsetLeft + ((x0 + x1) / 2) * z - viewer.clientWidth / 2);
    }
  }

  // the next click outside « Détails » (on the page, a tool) puts the frame away
  document.addEventListener("pointerdown", (e) => {
    if (marked && !(e.target.closest && e.target.closest("#js-details-list"))) clearMark();
  }, true);

  // ---- step 69, point 8: the frames of the fields of a calculation ------------------------------
  //
  // From `calculations` of GET /api/javascript (read without running anything, so also with the
  // JavaScript blocked and for the usual calculations the editor makes itself): the fields a
  // calculation reads (inputs) get a dashed blue frame, the fields it fills (results) a green one
  // with a badge « fx ». A click on a result lights the background of its inputs, a second one puts
  // them out. Classes and badges of the controls of #form-layer (formulaire.js), drawn again each
  // time that layer is: nothing of it is in the PDF, saved or printed. Option « Encadrer les champs
  // de calcul » (setting encadrer_calculs of options.js) shows or hides them.

  let lit = null;           // the name of the result whose inputs are lit
  let framesLayer = null;   // the #form-layer observed
  const framesWatch = new MutationObserver(() => drawFrames());

  function framesOn() {
    return !Editor.reglage || Editor.reglage("encadrer_calculs") !== false;
  }

  function drawFrames() {
    const layer = $("form-layer");
    if (!layer) return;
    framesWatch.disconnect();   // the changes made here are not one more redraw to follow
    const calcs = framesOn() && state && Editor.state.doc ? (state.calculations || []) : [];
    const results = new Set(calcs.map((c) => c.result));
    const inputs = new Set(calcs.flatMap((c) => c.inputs));
    if (lit !== null && !results.has(lit)) lit = null;
    const litInputs = new Set(calcs.filter((c) => c.result === lit).flatMap((c) => c.inputs));
    for (const badge of layer.querySelectorAll(".e69-fx")) badge.remove();
    for (const control of layer.querySelectorAll(".e08f-field")) {
      const box = control.e08Box || control;
      const name = control.e08Field ? control.e08Field.name : null;
      const result = results.has(name);
      box.classList.toggle("e69-result", result);
      box.classList.toggle("e69-input", !result && inputs.has(name));
      box.classList.toggle("e69-lit", litInputs.has(name));
      if (result && box.style.left) {
        const badge = el("span", "e69-fx", "fx");
        badge.setAttribute("aria-hidden", "true");
        badge.style.setProperty("--l", (parseFloat(box.style.left) + parseFloat(box.style.width)) + "px");
        badge.style.setProperty("--t", box.style.top);
        layer.appendChild(badge);
      }
    }
    framesLayer = layer;
    framesWatch.observe(layer, { childList: true, subtree: true, attributes: true, attributeFilter: ["style"] });
  }

  // a click on a result (a read only one too: the point is tested, a disabled control takes no
  // click) lights its inputs, a second click puts them out; the gesture of the control is untouched
  document.addEventListener("pointerdown", (e) => {
    if (!framesLayer || e.button !== 0) return;
    const hit = document.elementFromPoint(e.clientX, e.clientY);
    const box = hit && hit.closest && hit.closest("#form-layer .e69-result");
    if (!box) return;
    const field = box.e08Field || (box.querySelector(".e08f-field") || {}).e08Field;
    if (!field) return;
    lit = lit === field.name ? null : field.name;
    drawFrames();
  }, true);

  window.addEventListener("editor-reglages", () => drawFrames());

  function renderDetails(body, footer) {
    const s = state;
    clearMark();
    body.replaceChildren();
    footer.replaceChildren();
    body.appendChild(el("p", "js-summary", sentence(s)));
    const live = el("p", "sr-only");   // step 70, B09: « rien à montrer » announced (showPlace)
    live.id = "js-details-live";
    live.setAttribute("aria-live", "polite");
    body.appendChild(live);
    const list = el("ul", "js-list");
    list.id = "js-details-list";
    for (const script of s.scripts) {
      const item = el("li", "js-item js-" + script.class);
      const where = [script.trigger];
      if (script.field) where.push("champ « " + script.field + " »");
      if (script.page) where.push("page " + script.page);
      item.append(el("p", "js-class", CLASS_NAMES[script.class] || script.class),
        el("p", "js-where", where.join(", ")), el("p", "js-reason", script.reason));
      if (script.head) item.appendChild(el("pre", "js-code", script.head));
      // step 69, point 7: a click (or Entrée, Espace) shows where the script acts
      item.tabIndex = 0;
      item.setAttribute("role", "button");
      item.setAttribute("aria-pressed", "false");
      item.title = script.rect ? "Montrer où ce script agit dans la page" : "Ce script n'a pas d'endroit dans une page";
      item.addEventListener("click", (e) => {
        if (e.target.closest && e.target.closest("pre") && window.getSelection && String(window.getSelection())) return;
        showPlace(script, item);
      });
      item.addEventListener("keydown", (e) => {
        if (e.target !== item || (e.key !== "Enter" && e.key !== " ")) return;
        e.preventDefault();
        showPlace(script, item);
      });
      list.appendChild(item);
    }
    body.appendChild(list);
    body.appendChild(el("p", "js-always", "Toujours bloqué, même autorisé : envoi du formulaire, adresse web, mail, "
      + "lancement d'un programme, fichier joint extrait, autre document, impression demandée par le PDF. "
      + "Rien ne sort jamais du fichier."));
    if (s.allowed) {
      footer.appendChild(button("Bloquer le JavaScript", "", () => choose(false, false), "js-details-block"));
    } else {
      // B02, B03: a script hidden in an action not of type JavaScript, which MuPDF would run:
      // never allowed, the reason said instead of the button
      if (s.stray || (s.scripts || []).some((x) => x.stray)) footer.appendChild(el("p", "js-stray", STRAY));
      else footer.appendChild(button(s.dangerous ? "Activer quand même" : "Activer les calculs", "primary",
        () => choose(true, true), "js-details-activate"));
      footer.appendChild(button("Laisser bloqué", "", () => {
        keepBlocked(s);
        drawBanner();
        closeDetails();
      }, "js-details-keep"));
    }
  }

  // ---- reading and choosing -------------------------------------------------------------------

  function tell(messages) {
    for (const m of messages || []) {
      if (m.kind === "alert") Editor.notify("info", "Message du PDF : " + m.text);
      else if (m.kind === "refused") Editor.notify("warning", "Action du PDF refusée (« " + m.text
        + " ») : PurePDF ne laisse rien sortir du fichier.");
      else if (m.kind === "rejected") Editor.notify("warning", "Le PDF refuse la valeur « " + m.text
        + " » : la valeur d'avant est remise.");
      else if (m.kind === "error") Editor.notify("warning", "Un script du PDF s'est arrêté sur une erreur : " + m.text);
    }
  }

  // byUser: the reply of the user's own choice, which choose() tells itself
  function take(reply, byUser) {
    const before = state;
    state = reply;
    tell(reply.messages);
    if (reply.allowed) { dismissed.delete(reply.open_id); reblocked.delete(reply.open_id); }
    if (reply.javascript && !reply.allowed) {
      const told = warned.get(reply.open_id);
      const wasAllowed = !!(before && before.open_id === reply.open_id && before.allowed);
      // B16: a block chosen by the user is his answer for these scripts, as « Laisser bloqué »
      if (byUser) { keepBlocked(reply); reblocked.delete(reply.open_id); }
      // B18 (step 69): allowed before, whatever the way (banner, lock, memory, « Options »), and
      // blocked by a change of content: told « de nouveau bloqué », never the first-opening line
      if (!byUser && wasAllowed) {
        reblocked.add(reply.open_id);
        Editor.notify("warning", BLOCKED_AGAIN);
      } else if (told === undefined) Editor.notify("warning", WARNING);
      else if (!byUser && !within(reply, told)) Editor.notify("warning", MORE_BLOCKED);
      warned.set(reply.open_id, new Set(scriptKeys(reply)));
    }
    drawBanner();
    drawLocks();
    if (details) renderDetails(details.body, details.footer);
    drawFrames();
  }

  async function read() {
    const doc = Editor.state.doc;
    if (!doc) {
      state = null;
      readFor = null;
      drawBanner();
      drawLocks();
      drawFrames();
      return;
    }
    if (doc.revision === readFor) return;
    readFor = doc.revision;
    const mine = ++ticket;
    let reply;
    try {
      reply = await Editor.api("/api/javascript", { quiet: true });
    } catch (e) {
      if (mine === ticket) readFor = null;
      return;
    }
    if (mine !== ticket) return;
    take(reply);
  }

  async function choose(allowed, confirm) {
    let reply;
    try {
      reply = await Editor.api("/api/javascript", { method: "POST", json: { allowed, confirm },
        handle: ["javascript_confirm", "javascript_stray"] });
    } catch (e) {
      if (e.code === "javascript_confirm") openDetails();
      else if (e.code === "javascript_stray") Editor.notify("warning", STRAY);
      return;
    }
    ++ticket;
    readFor = Editor.state.doc ? Editor.state.doc.revision : null;
    take(reply, true);
    Editor.notify(allowed ? "success" : "info", allowed ? "JavaScript autorisé pour ce fichier : les calculs se font."
      : "JavaScript bloqué pour ce fichier.");
    closeDetails();
    if (Editor.refresh) await Editor.refresh();
  }

  window.EditorJavascript = { section, state: () => state, details: openDetails };
  Editor.on("change", () => { read(); });
  read();
})();
