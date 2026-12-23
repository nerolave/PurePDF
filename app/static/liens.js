/*
 * liens.js: links and bookmarks followed as in a PDF reader (step 38).
 *
 * Links. Each .page-slot gets a .e38-layer (a grid item of the slot, without pointer events)
 * holding one .e38-zone per link of GET /api/liens/page/<n>, placed in points of the displayed
 * page and scaled by --page-zoom; the zones only say where the links are (the tests read them),
 * the mouse is read by this script on #viewer. Over a link, on the page itself (its image, its
 * slot, the text layer of step 33; never a field, a case or a mark laid over it), the pointer is
 * a hand and a tooltip (#e38-tip, role tooltip) says where the link goes. A press then a release
 * without a move of more than 4 pixels follows it; a drag selects text as ever (step 33). While
 * another tool is in use (the rule of selection.js: #tool-pill shown, a command pressed, or
 * « Préparer » of Formulaire), its clicks stay its own: a link is followed by Ctrl+click, whose
 * press, release and click are then kept from the tool.
 *
 * Following a target (the kinds of app/engine/liens.py): a page goes there at the position and
 * zoom of its destination (XYZ, Fit, FitH, FitV, FitR); an address asks « Ouvrir … dans votre
 * navigateur ? » (#e38-open), and only « Ouvrir » sends POST /api/liens/ouvrir with the place of
 * the link and the revision of the reading that showed it (the engine reads the address from the
 * document, and opens nothing if it changed since); another PDF opens in a new tab
 * (Editor.tabs of step 34 when present, else in place, after the question of the changes not
 * saved), then goes to its page; any refusal says why in the messages.
 *
 * The navigation pane (recipe points 6 and 6 bis): the column of the thumbnails (nav.thumbs) gets
 * two tabs in its header (role tablist « Volet de navigation »): « Pages », the caption that was
 * there (.thumbs-h .cap, its style kept), and « Signets », of the same style; the tab chosen is
 * underlined. « Signets » shows #e38-marks: the tree (role tree) of GET /api/liens/signets with its
 * folds and, facing each bookmark, the number of its page; a click or Entrée on an item follows it
 * as a link and the pane stays open; the item of the part shown is marked (aria-current="true")
 * and follows the scroll. Every document opens the pane on « Pages » (step 67, end of the rule of
 * step 38 that opened it on « Signets »); « Signets » stays one click away. The button #e38-toggle (icon alone, first in the zoom pill) hides and shows
 * the pane, by --thumbs-w of #layout set to 0; the grip .e38-grip on its right edge (role
 * separator, arrows too) sets its width. All of it is the state of this page, so each tab of
 * step 34 keeps its own: tab chosen, folds, width, shown or hidden.
 *
 * History: every link or bookmark followed pushes the view left (page, place in it, zoom);
 * « Précédent » (Alt+Gauche) and « Suivant » (Alt+Droite), two buttons put at the start of the
 * zoom pill, walk it. Each tab of step 34 is a page of its own, so each keeps its own history;
 * another document empties it.
 *
 * Uses Editor.setZoom and Editor.showAt of core.js when they exist (step 38 adds them after the
 * merge of step 33), else the buttons of the zoom and the scroll of #viewer.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const viewer = $("viewer");
  const frame = $("app-frame");
  const BUSY = '.toolbar [aria-pressed="true"]';
  const MOVE_PX = 4;

  const MESSAGES = {
    missing: "Ce lien mène à une page qui n'existe pas.",
    launch: "Ce lien lance un programme\u00a0: PurePDF ne le suit pas, par sécurité.",
    script: "Ce lien exécute un script\u00a0: PurePDF ne le suit pas, par sécurité.",
    network: "Ce lien mène à un fichier sur un autre ordinateur du réseau\u00a0: PurePDF ne l'ouvre pas, par sécurité. Ouvrez-le vous-même avec « Ouvrir ».",
    unsupported: "Ce lien demande une action que PurePDF ne sait pas faire.",
    unplaced: "Ce lien nomme un fichier sans dire où il se trouve\u00a0: PurePDF ne sait pas le situer. Ouvrez-le vous-même avec « Ouvrir ».",
    hidden: "Ce lien porte un caractère invisible ou de mise en forme, qui peut masquer sa vraie cible\u00a0: PurePDF ne le suit pas, par sécurité.",
    liens_refused_hidden: "Ce lien porte un caractère invisible ou de mise en forme, qui peut masquer sa vraie cible\u00a0: PurePDF ne le suit pas, par sécurité.",
    liens_stale: "Le document a changé\u00a0: les liens sont relus, recommencez.",
    liens_no_such_link: "Ce lien n'existe plus dans le document.",
    liens_no_such_page: "Cette page n'existe pas.",
    liens_refused_scheme: "Cette adresse ne s'ouvre pas\u00a0: seules les adresses http, https et mailto s'ouvrent.",
    liens_not_uri: "Ce lien n'est pas une adresse internet.",
    liens_open_failed: "L'adresse n'a pas pu être ouverte\u00a0: aucun navigateur ne l'a prise.",
    liens_bad_request: "Cette action n'a pas abouti. Réessayez.",
  };
  const CODES = Object.keys(MESSAGES).filter((k) => k.startsWith("liens_"));

  // ---- style ---------------------------------------------------------------------------------

  const style = document.createElement("style");
  style.textContent = `
.e38-layer{grid-area:1/1;position:relative;width:100%;height:100%;pointer-events:none;z-index:0}
.e38-zone{position:absolute;left:calc(var(--x) * var(--page-zoom, 1) * 1px);top:calc(var(--y) * var(--page-zoom, 1) * 1px);width:calc(var(--w) * var(--page-zoom, 1) * 1px);height:calc(var(--h) * var(--page-zoom, 1) * 1px)}
#viewer.e38-hand .page-slot, #viewer.e38-hand .page-slot *{cursor:pointer !important}
#e38-tip{position:fixed;z-index:60;max-width:420px;padding:5px 9px;border-radius:var(--r);background:var(--float);box-shadow:var(--float-shadow);color:var(--text);font-size:12px;line-height:1.35;pointer-events:none;overflow-wrap:anywhere;text-align:left}
#e38-tip[hidden]{display:none}
#e38-open p{margin:0 0 6px;overflow-wrap:anywhere}
#e38-open .e38-uri{font:500 12.5px var(--mono);color:var(--text);max-height:8em;overflow:auto}
#e38-open .e38-acts{display:flex;gap:8px;justify-content:flex-end;margin-top:14px}
.e38-nav{display:inline-flex;align-items:center}
.e38-nav[hidden]{display:none}
.e38-nav .zb:not(#e38-toggle) svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.thumbs{position:relative}
.thumbs-h:has(.e38-tabs){flex-wrap:wrap;row-gap:4px}
.thumbs-h .e38-tabs{display:flex;align-items:center;gap:10px;flex:0 0 auto}
.thumbs-h .e38-tab{cursor:pointer;padding:2px 0;border-radius:0;user-select:none}
.thumbs-h .e38-tab[aria-selected="true"]{box-shadow:inset 0 -2px 0 var(--accent)}
.thumbs-h .e38-tab:focus{outline:none}
.thumbs-h .e38-tab:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.thumbs[data-e38-tab="signets"] .thumbs-h > b{display:none}
/* on « Signets » the thumbnails keep their box, hidden under the tree: core.js gives them their
   address as lazy images, and a lazy image without a box is never asked (B12) */
.thumbs[data-e38-tab="signets"] #thumbnails{position:absolute;left:0;right:0;top:0;bottom:0;visibility:hidden;pointer-events:none}
.thumbs:not([data-e38-tab="signets"]) #e38-marks{display:none}
#e38-marks{flex:1;min-height:0;overflow:auto;padding:2px 6px 12px 4px;scrollbar-width:thin;scrollbar-color:var(--scroll) transparent;text-align:left}
#app-frame[data-e38-volet="masque"] .thumbs{visibility:hidden;border-right:0}
.e38-grip{position:absolute;top:0;right:-4px;width:8px;height:100%;cursor:col-resize;z-index:7;touch-action:none}
.e38-grip:hover, .e38-grip:focus-visible, .e38-grip.e38-drag{background:linear-gradient(to right,transparent 3px,var(--accent) 3px,var(--accent) 5px,transparent 5px);outline:none}
#app-frame[data-e38-volet="masque"] .e38-grip{display:none}
#e38-toggle svg{width:18px;height:18px;transform:scaleX(-1)}
#stage > #e38-toggle{position:absolute;left:10px;bottom:10px;z-index:6;background:var(--float);box-shadow:var(--float-shadow)}
#e38-marks .e38-tree, #e38-marks .e38-tree ul{list-style:none;margin:0;padding:0}
#e38-marks .e38-tree ul{padding-left:12px}
#e38-marks .e38-row{display:flex;align-items:flex-start;gap:0;border-radius:var(--r);cursor:pointer;color:var(--text)}
#e38-marks .e38-row:hover{background:var(--chrome-2)}
#e38-marks .e38-fold{flex:none;width:20px;height:26px;min-height:0;padding:0;display:inline-flex;align-items:center;justify-content:center;background:none;box-shadow:none;color:var(--muted);border-radius:var(--r)}
#e38-marks .e38-fold svg{width:13px;height:13px;transition:transform .12s}
#e38-marks [aria-expanded="false"] > .e38-row .e38-fold svg{transform:rotate(-90deg)}
#e38-marks .e38-gap{flex:none;width:20px}
#e38-marks .e38-go{flex:1;min-width:0;padding:4px 4px 4px 2px;font-size:12.5px;line-height:1.35;overflow-wrap:anywhere}
#e38-marks .e38-pg{flex:none;padding:5px 4px 4px 6px;font:500 11px var(--mono);color:var(--muted)}
#e38-marks [role="treeitem"]:focus{outline:none}
#e38-marks [role="treeitem"]:focus-visible > .e38-row{outline:2px solid var(--accent);outline-offset:-2px}
#e38-marks [aria-current="true"] > .e38-row{background:var(--accent-soft)}
#e38-marks [aria-current="true"] > .e38-row .e38-go{color:var(--accent-ink);font-weight:600}
#e38-marks [aria-expanded="false"] > ul{display:none}
#e38-marks .e38-none{margin:6px 8px;color:var(--muted);font-size:12.5px;line-height:1.4}
@media print{#e38-toggle, .e38-grip, #e38-tip, .e38-nav{display:none !important}}
`;
  document.head.appendChild(style);

  // ---- state ---------------------------------------------------------------------------------

  const links = new Map();     // page -> {revision, links} (or a promise while asked)
  let marks = null;            // {revision, items} of the bookmarks, or null
  let seenRevision = null;
  const back = [];             // views to go back to: {page, dx, dy, zoom}
  const ahead = [];
  let press = null;            // {x, y, page, link, ctrl, busy, slot}
  let eatClick = false;
  let lastMove = null;         // the last mouse event over #viewer, to test again when links arrive

  function revision() {
    return Editor.state.doc ? Editor.state.doc.revision : null;
  }

  function busy() {
    const pill = $("tool-pill");
    return (!!pill && !pill.hidden) || !!document.querySelector(BUSY) || (frame && frame.dataset.formulaire === "preparer");
  }

  function slotOf(i) {
    return viewer.querySelector('.page-slot[data-page="' + i + '"]');
  }

  // ---- the links of a page -------------------------------------------------------------------

  function linksOf(i) {
    const rev = revision();
    const known = links.get(i);
    if (known && known.revision === rev) return known.links ? known : null;  // known, or asked
    const entry = { revision: rev, links: null, asking: true };
    links.set(i, entry);
    Editor.api("/api/liens/page/" + i + "?revision=" + rev, { quiet: true, background: true }).then((answer) => {
      if (links.get(i) !== entry || revision() !== rev) return;
      entry.links = answer.links || [];
      entry.asking = false;
      drawLayer(i);
      if (lastMove) hover(lastMove);
    }, () => {
      if (links.get(i) === entry) links.delete(i);
    });
    return null;
  }

  function drawLayer(i) {
    const slot = slotOf(i);
    const entry = links.get(i);
    if (!slot || !entry || !entry.links) return;
    let layer = slot.querySelector(":scope > .e38-layer");
    if (!layer) {
      layer = document.createElement("div");
      layer.className = "e38-layer";
      layer.setAttribute("aria-hidden", "true");
      // first in the slot, never last: core.js keeps the reading image pressed as the last child
      // of its slot (coverUntilLoaded), and a layer after it would make it move under the press,
      // which drops the click of Chromium (e12, a click on a reading page). Positioned, the layer
      // still paints over the images.
      slot.insertBefore(layer, slot.firstChild);
    }
    if (layer.dataset.rev === String(entry.revision)) return;
    layer.dataset.rev = String(entry.revision);
    layer.textContent = "";
    for (const l of entry.links) {
      const z = document.createElement("span");
      z.className = "e38-zone";
      z.dataset.id = String(l.id);
      z.dataset.kind = l.kind;
      const [x0, y0, x1, y1] = l.rect;
      z.style.setProperty("--x", String(x0));
      z.style.setProperty("--y", String(y0));
      z.style.setProperty("--w", String(x1 - x0));
      z.style.setProperty("--h", String(y1 - y0));
      layer.appendChild(z);
    }
  }

  // The visible pages get their links once their slot is shown.
  function prefetch() {
    if (!Editor.state.doc) return;
    const top = viewer.scrollTop, bottom = top + viewer.clientHeight;
    for (const slot of viewer.querySelectorAll(".page-slot")) {
      if (slot.offsetTop + slot.offsetHeight < top || slot.offsetTop > bottom) continue;
      const i = Number(slot.dataset.page);
      if (linksOf(i)) drawLayer(i);
    }
  }

  // The link under a mouse event, on the page itself: {page, link, slot} or null.
  function linkAt(e) {
    if (!Editor.state.doc || !viewer.contains(e.target)) return null;
    const t = e.target;
    const slot = t.closest ? t.closest(".page-slot") : null;
    if (!slot) return null;
    const onPage = t === slot || t.id === "page-image" || t.classList.contains("page-read") ||
      t.classList.contains("page-cover") || !!(t.closest && t.closest(".sel-layer"));
    if (!onPage) return null;
    const i = Number(slot.dataset.page);
    const entry = linksOf(i);
    if (!entry) return null;
    const box = slot.getBoundingClientRect();
    const page = Editor.state.doc.pages[i];
    if (!page || !box.width) return null;
    const scale = box.width / page.width;
    const x = (e.clientX - box.left) / scale, y = (e.clientY - box.top) / scale;
    // the last link of the page drawn on top wins, as the annotations are drawn in order
    for (let k = entry.links.length - 1; k >= 0; k--) {
      const l = entry.links[k];
      if (x >= l.rect[0] && x <= l.rect[2] && y >= l.rect[1] && y <= l.rect[3]) return { page: i, link: l, slot, revision: entry.revision };
    }
    return null;
  }

  // ---- what a link says ----------------------------------------------------------------------

  function fileName(path) {
    return String(path || "").split(/[\\/]/).pop();
  }

  function describe(t) {
    switch (t.kind) {
      case "page": return t.name ? "« " + t.name + " », page " + (t.page + 1) : "Page " + (t.page + 1);
      case "uri": return t.uri;
      case "file": return "Fichier " + fileName(t.file) + (t.name ? ", « " + t.name + " »"
        : t.page !== null && t.page !== undefined ? ", page " + (t.page + 1) : "");
      case "named": return { NextPage: "Page suivante", PrevPage: "Page précédente", FirstPage: "Première page", LastPage: "Dernière page" }[t.action];
      case "missing": return t.name ? "« " + t.name + " »\u00a0: destination introuvable" : "Destination introuvable";
      case "refused":
        if (t.reason === "launch") return "Lance un programme\u00a0: refusé";
        if (t.reason === "script") return "Exécute un script\u00a0: refusé";
        if (t.reason === "scheme") return t.uri + "\u00a0: adresse refusée";
        if (t.reason === "network") return "Fichier sur le réseau\u00a0: refusé";
        if (t.reason === "not_pdf") return "Fichier " + fileName(t.file) + "\u00a0: refusé";
        if (t.reason === "hidden") return "Cible masquée par un caractère invisible\u00a0: refusé";
        if (t.reason === "unplaced") return "Fichier " + fileName(t.file) + "\u00a0: emplacement inconnu";
        return "Action non prise en charge";
      default: return "";
    }
  }

  // ---- the tooltip and the hand ----------------------------------------------------------------

  const tip = document.createElement("div");
  tip.id = "e38-tip";
  tip.setAttribute("role", "tooltip");
  tip.hidden = true;
  document.body.appendChild(tip);

  function hideTip() {
    tip.hidden = true;
    viewer.classList.remove("e38-hand");
  }

  function hover(e) {
    lastMove = { target: e.target, clientX: e.clientX, clientY: e.clientY, ctrlKey: e.ctrlKey };
    const hit = linkAt(e);
    if (!hit || (busy() && !e.ctrlKey)) {
      hideTip();
      return;
    }
    viewer.classList.add("e38-hand");
    const text = describe(hit.link);
    if (tip.textContent !== text) tip.textContent = text;
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let left = e.clientX + 14, top = e.clientY + 18;
    if (left + w > window.innerWidth - 8) left = Math.max(8, window.innerWidth - 8 - w);
    if (top + h > window.innerHeight - 8) top = Math.max(8, e.clientY - h - 10);
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  }

  viewer.addEventListener("mousemove", hover);
  viewer.addEventListener("mouseleave", () => { lastMove = null; hideTip(); });
  viewer.addEventListener("scroll", () => { hideTip(); requestAnimationFrame(prefetch); }, { passive: true });
  for (const type of ["keydown", "keyup"]) {
    window.addEventListener(type, (e) => {
      if (e.key === "Control" && lastMove) hover({ ...lastMove, ctrlKey: e.type === "keydown" });
    });
  }

  // ---- the gesture ---------------------------------------------------------------------------

  // A press on a link: kept to tell a click from a drag. Under another tool, a Ctrl+press is
  // kept from that tool (stopped at the window, before any listener of the page).
  function stopForTool(e) {
    e.stopImmediatePropagation();
    e.preventDefault();
  }

  window.addEventListener("mousedown", (e) => {
    press = null;
    if (e.button !== 0) return;
    const hit = linkAt(e);
    if (!hit) return;
    const underTool = busy();
    if (underTool && !e.ctrlKey) return;
    press = { x: e.clientX, y: e.clientY, page: hit.page, link: hit.link, revision: hit.revision, underTool };
    if (underTool) stopForTool(e);
  }, true);

  window.addEventListener("pointerdown", (e) => {
    // the press handed by core.js to a reading page is let through: core makes it current
    if (e.button !== 0 || !busy() || !e.ctrlKey) return;
    if (linkAt(e)) e.stopPropagation();
  }, true);

  window.addEventListener("mouseup", (e) => {
    const p = press;
    if (!p || e.button !== 0) return;
    if (p.underTool) stopForTool(e);
    press = null;
    // step 71: the end of a touch that made no tap (main.js) follows nothing
    if (e.noTap || Math.hypot(e.clientX - p.x, e.clientY - p.y) > MOVE_PX) return;
    eatClick = true;
    setTimeout(() => { eatClick = false; }, 0);
    follow(p.link, { page: p.page, link: p.link.id, revision: p.revision });
  }, true);

  window.addEventListener("click", (e) => {
    if (!eatClick) return;
    eatClick = false;
    e.stopImmediatePropagation();
    e.preventDefault();
  }, true);

  // ---- going to a destination ------------------------------------------------------------------

  function pads() {
    const s = getComputedStyle(viewer);
    return { top: parseFloat(s.paddingTop) || 0, left: parseFloat(s.paddingLeft) || 0,
             right: parseFloat(s.paddingRight) || 0, bottom: parseFloat(s.paddingBottom) || 0 };
  }

  function here() {
    const doc = Editor.state.doc;
    if (!doc) return null;
    const i = Editor.state.page;
    const slot = slotOf(i);
    if (!slot) return null;
    const zoom = Editor.state.zoom;
    const pad = pads();
    return { page: i, dy: (viewer.scrollTop + pad.top - slot.offsetTop) / zoom,
             dx: viewer.scrollLeft / zoom, zoom };
  }

  function setZoom(z) {
    z = Math.min(8, Math.max(0.1, z));
    if (Math.abs(z - Editor.state.zoom) < 1e-6) return;
    // step 95: a link followed is no zoom by hand, « Une page » stays
    if (Editor.setZoom) Editor.setZoom(z, Editor.state.onePage);
  }

  // The view: page i, the point (x, y) of the displayed page at the top left of the view (either
  // may be null: the left kept, the top of the page), at the zoom given.
  function showAt(i, x, y, zoom) {
    if (!Editor.state.doc || !Editor.state.doc.pages[i]) return;
    if (zoom) setZoom(zoom);
    const z = Editor.state.zoom;
    const slot = slotOf(i);
    if (!slot) return;
    const pad = pads();
    const top = slot.offsetTop + (y || 0) * z - pad.top;
    const left = x === null || x === undefined ? null : Math.max(0, slot.offsetLeft + x * z - pad.left);
    if (Editor.showAt) {
      Editor.showAt(i, top, left);
    } else {
      viewer.scrollTop = top;
      if (left !== null) viewer.scrollLeft = left;
    }
  }

  // Step 36 (B01): « Page suivante » and « Page précédente » go by a row of pages side by side,
  // to its first page; at the last (first) row they stay on (go to) the last (first) page.
  function rowStep(cur, dir) {
    const all = [...viewer.querySelectorAll("#page-column > .page-slot")];
    const last = Editor.state.doc.page_count - 1;
    if (!all[cur] || all.length !== last + 1) return Math.max(0, Math.min(last, cur + dir));
    const top = all[cur].offsetTop;
    if (dir > 0) {
      const next = all.findIndex((s) => s.offsetTop > top);
      return next < 0 ? cur : next;
    }
    let prev = -1;
    for (let k = cur - 1; k >= 0; k--) if (all[k].offsetTop < top) { prev = k; break; }
    if (prev < 0) return 0;
    const above = all[prev].offsetTop;
    while (prev > 0 && all[prev - 1].offsetTop === above) prev--;
    return prev;
  }

  function goToPage(t) {
    const doc = Editor.state.doc;
    const page = doc.pages[t.page];
    const pad = pads();
    const availW = viewer.clientWidth - pad.left - pad.right - 2;
    const availH = viewer.clientHeight - pad.top - pad.bottom;
    const point = t.point || [null, null];
    if (t.fit === "Fit") {
      showAt(t.page, null, 0, Math.min(availW / page.width, availH / page.height));
    } else if (t.fit === "FitH") {
      showAt(t.page, null, point[1], availW / page.width);
    } else if (t.fit === "FitV") {
      showAt(t.page, point[0], 0, availH / page.height);
    } else if (t.fit === "FitR" && t.view) {
      const [x0, y0, x1, y1] = t.view;
      const z = Math.min(availW / Math.max(1, x1 - x0), availH / Math.max(1, y1 - y0));
      showAt(t.page, x0, y0, z);
    } else {
      // XYZ: a null top keeps the place in the page only on the same page
      let y = point[1];
      if (y === null) {
        const now = here();
        y = now && now.page === t.page ? now.dy : 0;
      }
      showAt(t.page, point[0], y, t.zoom || null);
    }
  }

  function remember() {
    const now = here();
    if (!now) return;
    back.push(now);
    if (back.length > 100) back.shift();
    ahead.length = 0;
    drawNav();
  }

  function restore(view) {
    if (!Editor.state.doc || !Editor.state.doc.pages[view.page]) return;
    showAt(view.page, null, view.dy, view.zoom);
    viewer.scrollLeft = view.dx * Editor.state.zoom;
  }

  function walk(from, to) {
    if (!from.length || !Editor.state.doc) return;
    const now = here();
    const view = from.pop();
    if (now) to.push(now);
    restore(view);
    drawNav();
  }

  // ---- following a target ----------------------------------------------------------------------

  async function follow(t, source) {
    const doc = Editor.state.doc;
    if (!doc) return;
    if (t.kind === "page") {
      if (!doc.pages[t.page]) { Editor.notify("error", MESSAGES.missing); return; }
      remember();
      goToPage(t);
    } else if (t.kind === "named") {
      const last = doc.page_count - 1, cur = Editor.state.page;
      const to = { NextPage: rowStep(cur, 1), PrevPage: rowStep(cur, -1), FirstPage: 0, LastPage: last }[t.action];
      remember();
      showAt(to, null, 0, null);
    } else if (t.kind === "uri") {
      await askOpen(t.uri, source);
    } else if (t.kind === "file") {
      await openOther(t);
    } else if (t.kind === "missing") {
      Editor.notify("error", MESSAGES.missing);
    } else if (t.kind === "refused") {
      if (t.reason === "scheme") {
        Editor.notify("error", "Ce lien mène à l'adresse « " + clip(t.uri) + " », que PurePDF n'ouvre pas\u00a0: seules les adresses http, https et mailto s'ouvrent.");
      } else if (t.reason === "not_pdf") {
        Editor.notify("error", "Ce lien mène au fichier « " + fileName(t.file) + " », qui n'est pas un PDF\u00a0: PurePDF ne l'ouvre pas.");
      } else {
        Editor.notify("error", MESSAGES[t.reason] || MESSAGES.unsupported);
      }
    }
  }

  function clip(text) {
    text = String(text || "");
    return text.length > 120 ? text.slice(0, 117) + "…" : text;
  }

  // The question before an address: only « Ouvrir » opens it.
  const dialog = document.createElement("dialog");
  dialog.id = "e38-open";
  dialog.setAttribute("aria-labelledby", "e38-open-title");
  dialog.innerHTML = '<h2 id="e38-open-title"></h2><p class="e38-uri" id="e38-open-uri"></p>' +
    '<p id="e38-open-note"></p><div class="e38-acts"><button type="button" class="btn ghost" value="no">Annuler</button>' +
    '<button type="button" class="btn primary" value="yes">Ouvrir</button></div>';
  document.body.appendChild(dialog);
  let answer = null;
  for (const b of dialog.querySelectorAll("button")) {
    b.addEventListener("click", () => { answer = b.value === "yes"; dialog.close(); });
  }

  function askOpen(uri, source) {
    const mail = /^mailto:/i.test(uri);
    $("e38-open-title").textContent = mail ? "Écrire ce message\u00a0?" : "Ouvrir cette adresse\u00a0?";
    $("e38-open-uri").textContent = uri;
    $("e38-open-note").textContent = mail
      ? "Ouvrir " + clip(uri) + " dans votre messagerie\u00a0?"
      : "Ouvrir " + clip(uri) + " dans votre navigateur\u00a0?";
    answer = null;
    return new Promise((resolve) => {
      dialog.addEventListener("close", async function done() {
        dialog.removeEventListener("close", done);
        if (answer) {
          try {
            await Editor.api("/api/liens/ouvrir", { json: source, handle: CODES });
            Editor.notify("info", mail ? "Adresse transmise à votre messagerie." : "Adresse ouverte dans votre navigateur.");
          } catch (e) {
            if (CODES.includes(e.code)) Editor.notify("error", MESSAGES[e.code]);
            if (e.code === "liens_stale") reset();
          }
        }
        resolve();
      });
      dialog.showModal();
      dialog.querySelector('button[value="no"]').focus();
    });
  }

  // Another PDF: a new tab (step 34) when the window has tabs, else in place; then its page.
  let pendingPage = null;    // {path, page}: the page to show once that document is open
  async function openOther(t) {
    if (!t.path) {
      Editor.notify("error", "Ce document n'a pas encore de fichier\u00a0: le PDF « " + fileName(t.file) + " » de ce lien ne peut pas être situé. Enregistrez d'abord le document.");
      return;
    }
    if (!t.exists) {
      Editor.notify("error", "Le fichier « " + fileName(t.file) + " » de ce lien est introuvable.");
      return;
    }
    const page = Number.isInteger(t.page) ? t.page : 0;
    const name = typeof t.name === "string" && t.name ? t.name : null;
    // the host of the tabs (Editor.tabs.openLink), or a tab of it (Editor.openLinkTab, its gesture)
    const inTab = (Editor.tabs && Editor.tabs.openLink) || Editor.openLinkTab;
    if (inTab) {
      inTab(t.path, page, name);
      return;
    }
    pendingPage = { path: t.path, page, name, file: t.file };
    const opened = await Editor._openPath(t.path);
    if (!opened) { pendingPage = null; return; }
    showPending();
  }

  function showPending() {
    const doc = Editor.state.doc;
    if (!pendingPage || !doc) return;
    if (String(doc.path || "").toLowerCase() !== String(pendingPage.path).toLowerCase()) return;
    const { page, name, file } = pendingPage;
    pendingPage = null;
    showPlace(Math.min(page, doc.page_count - 1), name, file);
  }

  // The place of the other PDF, now open: its named destination resolved there by the engine,
  // followed as an internal link (page, position, zoom); else its page.
  async function showPlace(page, name, file) {
    if (!name) {
      if (page > 0) showAt(page, null, 0, null);
      return;
    }
    const rev = revision();
    let answer = null;
    try {
      answer = await Editor.api("/api/liens/nom?name=" + encodeURIComponent(name) + "&revision=" + rev,
                                { quiet: true, handle: CODES });
    } catch (e) {
      answer = null;
    }
    if (revision() !== rev) return;  // another document or another state meanwhile
    const t = answer && answer.target;
    if (t && t.kind === "page" && Editor.state.doc.pages[t.page]) {
      goToPage(t);
    } else {
      Editor.notify("error", "La destination « " + name + " » est introuvable dans « " +
        fileName(file || (Editor.state.doc && Editor.state.doc.name)) + " »\u00a0: le PDF s'ouvre à sa première page.");
    }
  }

  // a tab of step 34 asked to show a page, or a named destination (Editor.tabs.openLink in the host)
  Editor.showLinkPage = (page, name) => {
    if (!Editor.state.doc) return;
    if (name) { showPlace(Number.isInteger(page) ? page : 0, name, Editor.state.doc.name); return; }
    if (Number.isInteger(page) && Editor.state.doc.pages[page]) showAt(page, null, 0, null);
  };

  // ---- Précédent and Suivant -----------------------------------------------------------------

  const ARROWS = { back: "M15 6l-6 6 6 6", ahead: "M9 6l6 6-6 6" };
  const navBox = document.createElement("span");
  navBox.className = "e38-nav";
  navBox.hidden = true;
  function navButton(id, label, keys, path, onClick) {
    const b = document.createElement("button");
    b.type = "button";
    b.id = id;
    b.className = "zb";
    b.setAttribute("aria-label", label);
    b.title = label + " (" + keys.replace("Alt+ArrowLeft", "Alt+Gauche").replace("Alt+ArrowRight", "Alt+Droite") + ")";
    b.setAttribute("aria-keyshortcuts", keys);
    b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="' + path + '"/></svg>';
    b.disabled = true;
    b.addEventListener("click", onClick);
    return b;
  }
  const backButton = navButton("e38-back", "Précédent", "Alt+ArrowLeft", ARROWS.back, () => walk(back, ahead));
  const aheadButton = navButton("e38-ahead", "Suivant", "Alt+ArrowRight", ARROWS.ahead, () => walk(ahead, back));
  const sep = document.createElement("span");
  sep.className = "vsep";
  sep.setAttribute("aria-hidden", "true");
  navBox.append(backButton, aheadButton, sep);
  const pill = $("zoom-pill");
  if (pill) pill.insertBefore(navBox, pill.firstChild);

  function drawNav() {
    navBox.hidden = !Editor.state.doc;
    // a button disabled under the focus hands it to its twin, as the zoom buttons do
    const focused = document.activeElement;
    backButton.disabled = !back.length;
    aheadButton.disabled = !ahead.length;
    if (focused && focused.disabled && (focused === backButton || focused === aheadButton)) {
      const other = focused === backButton ? aheadButton : backButton;
      if (!other.disabled) other.focus(); else viewer.focus({ preventScroll: true });
    }
  }

  window.addEventListener("keydown", (e) => {
    if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    // always kept from the browser: Alt+Gauche would leave the page of the editor
    e.preventDefault();
    if (document.querySelector("dialog[open]")) return;
    const t = e.target;
    if (t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable)) return;
    if (e.key === "ArrowLeft") walk(back, ahead); else walk(ahead, back);
  });

  // ---- the navigation pane: « Pages » and « Signets » -----------------------------------------

  const nav = document.querySelector("nav.thumbs");
  const layout = $("layout");
  const head = nav ? nav.querySelector(".thumbs-h") : null;
  const caption = head ? head.querySelector(".cap") : null;
  const MIN_W = 120;
  const MARKS_W = 240;          // the width of « Signets » until the user sets one
  let tab = "pages";
  let userWidth = null;         // the width the user dragged, in px
  let paneShown = true;
  let autoTab = true;           // the next bookmarks read choose the tab (a document just opened)
  let marksBox = null;
  let pagesTab = null;
  let marksTab = null;
  let toggleButton = null;
  let grip = null;

  function maxWidth() {
    return Math.max(MIN_W, Math.min(600, Math.round(window.innerWidth * 0.5)));
  }

  function applyWidth() {
    if (!layout) return;
    if (!paneShown) {
      layout.style.setProperty("--thumbs-w", "0px");
    } else if (userWidth) {
      layout.style.setProperty("--thumbs-w", Math.min(userWidth, maxWidth()) + "px");
    } else if (tab === "signets") {
      layout.style.setProperty("--thumbs-w", Math.min(MARKS_W, maxWidth()) + "px");
    } else {
      layout.style.removeProperty("--thumbs-w");  // the width of app.css
    }
    if (grip) {
      const w = Math.round(nav.getBoundingClientRect().width);
      grip.setAttribute("aria-valuenow", String(w));
      grip.setAttribute("aria-valuemax", String(maxWidth()));
    }
    // the layers of the other modules are placed again on the page, which moved
    window.dispatchEvent(new Event("resize"));
  }

  function setTab(which, focus) {
    tab = which;
    if (nav) nav.dataset.e38Tab = which;
    for (const [t, el] of [["pages", pagesTab], ["signets", marksTab]]) {
      if (!el) continue;
      el.setAttribute("aria-selected", t === which ? "true" : "false");
      el.tabIndex = t === which ? 0 : -1;
    }
    applyWidth();
    if (focus) (which === "pages" ? pagesTab : marksTab).focus();
    if (which === "signets") scrollCurrentIntoView();
  }

  // A tab chosen by the user: the bookmarks read later no longer choose it (B11; since B10 they
  // come after the links of the pages shown, and took back the thumbnails under the mouse)
  function chooseTab(which, focus) {
    autoTab = false;
    setTab(which, focus);
  }

  function setShown(shown) {
    paneShown = shown;
    if (frame) frame.dataset.e38Volet = shown ? "ouvert" : "masque";
    if (nav) nav.inert = !shown;
    const label = shown ? "Masquer le volet de navigation" : "Afficher le volet de navigation";
    toggleButton.setAttribute("aria-label", label);
    toggleButton.title = label;
    toggleButton.setAttribute("aria-expanded", shown ? "true" : "false");
    applyWidth();
  }

  function buildPane() {
    if (!nav || !head || !caption) return;
    if (!nav.id) nav.id = "e38-volet";
    const tabs = document.createElement("div");
    tabs.className = "e38-tabs";
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", "Volet de navigation");
    head.insertBefore(tabs, caption);
    // « Pages » is the caption of the column, its style kept; « Signets » is made of the same
    pagesTab = caption;
    marksTab = document.createElement("span");
    marksTab.className = "cap";
    marksTab.textContent = "Signets";
    for (const [el, id, controls] of [[pagesTab, "e38-tab-pages", "thumbnails"], [marksTab, "e38-tab-signets", "e38-marks"]]) {
      el.classList.add("e38-tab");
      el.id = id;
      el.setAttribute("role", "tab");
      el.setAttribute("aria-controls", controls);
      tabs.appendChild(el);
      el.addEventListener("click", () => chooseTab(el === pagesTab ? "pages" : "signets", false));
    }
    tabs.addEventListener("keydown", (e) => {
      if (e.altKey || e.ctrlKey || e.metaKey) return;  // Alt+Gauche is Précédent, not a tab
      if (e.key === "ArrowLeft" || e.key === "ArrowRight" || e.key === "Home" || e.key === "End") {
        e.preventDefault();
        const to = e.key === "Home" ? "pages" : e.key === "End" ? "signets" : tab === "pages" ? "signets" : "pages";
        chooseTab(to, true);
      } else if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        chooseTab(e.target === marksTab ? "signets" : "pages", true);
      }
    });
    marksBox = document.createElement("div");
    marksBox.id = "e38-marks";
    marksBox.setAttribute("role", "tabpanel");
    marksBox.setAttribute("aria-labelledby", "e38-tab-signets");
    nav.appendChild(marksBox);

    grip = document.createElement("div");
    grip.className = "e38-grip";
    grip.tabIndex = 0;
    grip.setAttribute("role", "separator");
    grip.setAttribute("aria-orientation", "vertical");
    grip.setAttribute("aria-label", "Largeur du volet de navigation");
    grip.setAttribute("aria-valuemin", String(MIN_W));
    grip.title = "Tirer pour régler la largeur du volet";
    nav.appendChild(grip);
    let dragging = null;
    grip.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      grip.setPointerCapture(e.pointerId);
      grip.classList.add("e38-drag");
      dragging = { left: nav.getBoundingClientRect().left, frame: 0, x: e.clientX };
    });
    grip.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      dragging.x = e.clientX;
      if (dragging.frame) return;
      dragging.frame = requestAnimationFrame(() => {
        if (!dragging) return;
        dragging.frame = 0;
        userWidth = Math.round(Math.min(maxWidth(), Math.max(MIN_W, dragging.x - dragging.left)));
        applyWidth();
      });
    });
    const stop = (e) => {
      if (!dragging) return;
      if (dragging.frame) cancelAnimationFrame(dragging.frame);
      userWidth = Math.round(Math.min(maxWidth(), Math.max(MIN_W, e.clientX - dragging.left)));
      dragging = null;
      grip.classList.remove("e38-drag");
      applyWidth();
    };
    grip.addEventListener("pointerup", stop);
    grip.addEventListener("pointercancel", stop);
    grip.addEventListener("keydown", (e) => {
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      const now = Math.round(nav.getBoundingClientRect().width);
      let to = null;
      if (e.key === "ArrowLeft") to = now - 16;
      else if (e.key === "ArrowRight") to = now + 16;
      else if (e.key === "Home") to = MIN_W;
      else if (e.key === "End") to = maxWidth();
      if (to === null) return;
      e.preventDefault();
      userWidth = Math.min(maxWidth(), Math.max(MIN_W, to));
      applyWidth();
    });

    toggleButton = document.createElement("button");
    toggleButton.type = "button";
    toggleButton.id = "e38-toggle";
    toggleButton.className = "zb";
    toggleButton.setAttribute("aria-controls", nav.id);
    toggleButton.appendChild(Editor.icon ? Editor.icon("sidebar") : document.createTextNode("≡"));
    toggleButton.addEventListener("click", () => setShown(!paneShown));
    // first in the zoom pill, before « Précédent »: laid over #viewer, it took the clicks of the
    // top left corner of the page area (B13)
    if (navBox.isConnected) navBox.insertBefore(toggleButton, navBox.firstChild);
    else ($("stage") || viewer.parentNode).appendChild(toggleButton);
    setShown(true);
    setTab("pages", false);
    // step 67: the arrow and the tab of volets.js fold and open the pane through these
    Editor.navPane = { shown: () => paneShown, set: (shown) => setShown(!!shown) };
  }

  let marksAsked = null;
  const folded = new Set();     // ids of the items the user folded or unfolded against the PDF

  function loadMarks() {
    const rev = revision();
    if (!Editor.state.doc) { marks = null; drawMarks(); return; }
    if (marks && marks.revision === rev) return;
    if (marksAsked === rev) return;
    marksAsked = rev;
    // the revision alone tells the documents apart: its counter is the process's, never reused
    // by another document (app/engine/document.py, _revisions)
    Editor.api("/api/liens/signets?revision=" + rev, { quiet: true, background: true }).then((answer) => {
      if (revision() !== rev) return;
      marks = answer;
      for (const m of marks.items) m.revision = answer.revision;  // the reading its address comes from
      if (autoTab) {
        autoTab = false;
        setTab("pages", false);  // step 67: « Pages », bookmarks or not
      }
      drawMarks();
    }, () => { if (marksAsked === rev) marksAsked = null; });
  }

  const SVG_CHEV = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 10l5 5 5-5"/></svg>';

  function drawMarks() {
    if (!marksBox) return;
    const scrolled = marksBox.scrollTop;
    const focusedId = document.activeElement && marksBox.contains(document.activeElement) &&
      document.activeElement.dataset ? document.activeElement.dataset.id : undefined;
    marksBox.textContent = "";
    if (!Editor.state.doc) {
      marksBox.append(note("Aucun document ouvert."));
      return;
    }
    if (!marks) {
      marksBox.append(note("Lecture des signets…"));
      return;
    }
    if (!marks.items.length) {
      marksBox.append(note("Ce document n'a pas de signet."));
      return;
    }
    const tree = document.createElement("ul");
    tree.className = "e38-tree";
    tree.setAttribute("role", "tree");
    tree.setAttribute("aria-label", "Signets");
    const stack = [{ level: 0, item: null }];
    for (const m of marks.items) {
      while (stack.length > 1 && stack[stack.length - 1].level >= m.level) stack.pop();
      const parent = stack[stack.length - 1];
      let list = tree;
      if (parent.item) {
        list = parent.item.querySelector(":scope > ul");
        if (!list) {
          list = document.createElement("ul");
          list.setAttribute("role", "group");
          parent.item.appendChild(list);
        }
      }
      const li = document.createElement("li");
      li.setAttribute("role", "treeitem");
      li.dataset.id = String(m.id);
      li.setAttribute("aria-level", String(m.level));
      li.tabIndex = -1;
      const t = m.target;
      const pageNo = t.kind === "page" ? String(t.page + 1) : "";
      li.setAttribute("aria-label", (m.title || "(sans titre)") + (pageNo ? ", page " + pageNo : ""));
      const row = document.createElement("div");
      row.className = "e38-row";
      row.title = describe(t);
      const gap = document.createElement("span");
      gap.className = "e38-gap";
      const go = document.createElement("span");
      go.className = "e38-go";
      go.textContent = m.title || "(sans titre)";
      const pg = document.createElement("span");
      pg.className = "e38-pg";
      pg.textContent = pageNo;
      pg.setAttribute("aria-hidden", "true");
      row.append(gap, go, pg);
      row.addEventListener("click", () => { focusItem(li); followMark(m); });
      li.appendChild(row);
      li.mark = m;
      list.appendChild(li);
      stack.push({ level: m.level, item: li });
    }
    // the folds: an item with children gets its button, open as the PDF says unless changed
    for (const li of tree.querySelectorAll("li")) {
      if (!li.querySelector(":scope > ul")) continue;
      const open = folded.has(li.mark.id) ? !li.mark.open : li.mark.open;
      li.setAttribute("aria-expanded", open ? "true" : "false");
      const fold = document.createElement("button");
      fold.type = "button";
      fold.className = "e38-fold";
      fold.tabIndex = -1;
      fold.setAttribute("aria-hidden", "true");
      fold.innerHTML = SVG_CHEV;
      fold.addEventListener("click", (e) => { e.stopPropagation(); toggle(li); focusItem(li); });
      const row = li.querySelector(":scope > .e38-row");
      row.replaceChild(fold, row.querySelector(":scope > .e38-gap"));
    }
    tree.addEventListener("keydown", treeKey);
    marksBox.append(tree);
    const again = focusedId !== undefined ? tree.querySelector('li[data-id="' + focusedId + '"]') : null;
    (again || tree.querySelector("li")).tabIndex = 0;
    if (again) again.focus({ preventScroll: true });
    marksBox.scrollTop = scrolled;
    markCurrent();
  }

  function note(text) {
    const p = document.createElement("p");
    p.className = "e38-none";
    p.textContent = text;
    return p;
  }

  function toggle(li, open) {
    const now = li.getAttribute("aria-expanded") === "true";
    const want = open === undefined ? !now : open;
    if (want === now) return;
    li.setAttribute("aria-expanded", want ? "true" : "false");
    if (want !== li.mark.open) folded.add(li.mark.id); else folded.delete(li.mark.id);
    markCurrent();
  }

  function shownItem(li) {
    for (let p = li.parentElement.closest("li"); p; p = p.parentElement.closest("li")) {
      if (p.getAttribute("aria-expanded") === "false") return false;
    }
    return true;
  }

  function visibleItems() {
    return [...marksBox.querySelectorAll("li[role=treeitem]")].filter(shownItem);
  }

  function focusItem(li) {
    if (!li) return;
    for (const other of marksBox.querySelectorAll("li[tabindex='0']")) other.tabIndex = -1;
    li.tabIndex = 0;
    li.focus({ preventScroll: false });
  }

  function treeKey(e) {
    // a key with Alt or Ctrl is the editor's (Alt+Gauche: Précédent), never a move in the tree
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const li = e.target.closest && e.target.closest("li[role=treeitem]");
    if (!li) return;
    const items = visibleItems();
    const k = items.indexOf(li);
    let handled = true;
    if (e.key === "ArrowDown") { if (k < items.length - 1) focusItem(items[k + 1]); }
    else if (e.key === "ArrowUp") { if (k > 0) focusItem(items[k - 1]); }
    else if (e.key === "Home") focusItem(items[0]);
    else if (e.key === "End") focusItem(items[items.length - 1]);
    else if (e.key === "ArrowRight") {
      if (li.getAttribute("aria-expanded") === "false") toggle(li, true);
      else if (li.getAttribute("aria-expanded") === "true") focusItem(li.querySelector(":scope > ul > li"));
    } else if (e.key === "ArrowLeft") {
      if (li.getAttribute("aria-expanded") === "true") toggle(li, false);
      else { const up = li.parentElement.closest("li[role=treeitem]"); if (up) focusItem(up); }
    } else if (e.key === "Enter" || e.key === " ") followMark(li.mark);
    else handled = false;
    if (handled) { e.preventDefault(); e.stopPropagation(); }
  }

  function followMark(m) {
    follow(m.target, { bookmark: m.id, revision: m.revision });
  }

  // The item of the part shown: the last one, in the order of the outline, whose page is at or
  // before the page shown (the bookmark of the part the page belongs to); hidden under a folded
  // item, that item is marked instead.
  function markCurrent() {
    if (!marksBox || !marks) return;
    const page = Editor.state.page;
    let best = null;
    for (const li of marksBox.querySelectorAll("li[role=treeitem]")) {
      const t = li.mark.target;
      if (t.kind === "page" && t.page <= page && (!best || t.page >= best.mark.target.page)) best = li;
    }
    while (best && !shownItem(best)) best = best.parentElement.closest("li[role=treeitem]");
    let changed = false;
    for (const li of marksBox.querySelectorAll("li[aria-current]")) {
      if (li !== best) { li.removeAttribute("aria-current"); changed = true; }
    }
    if (best && best.getAttribute("aria-current") !== "true") { best.setAttribute("aria-current", "true"); changed = true; }
    if (changed) scrollCurrentIntoView();
  }

  function scrollCurrentIntoView() {
    if (!marksBox || tab !== "signets" || !paneShown) return;
    const cur = marksBox.querySelector('li[aria-current="true"] > .e38-row');
    if (!cur) return;
    const box = marksBox.getBoundingClientRect(), r = cur.getBoundingClientRect();
    if (r.top < box.top || r.bottom > box.bottom) cur.scrollIntoView({ block: "nearest" });
  }

  buildPane();
  window.addEventListener("resize", () => {
    if (userWidth && userWidth > maxWidth()) applyWidthLater();
  });
  let widthFrame = 0;
  function applyWidthLater() {
    if (widthFrame) return;
    widthFrame = requestAnimationFrame(() => { widthFrame = 0; applyWidth(); });
  }

  // ---- wiring --------------------------------------------------------------------------------

  function reset() {
    links.clear();
    for (const layer of viewer.querySelectorAll(".e38-layer")) layer.remove();
    marksAsked = null;  // the tree shown stays until the new reading arrives
  }

  // Another document shown (opened, new, closed: the event "open" of core.js, after "change"):
  // its history, its bookmarks and the choice of the tab start again. A save as renames the
  // document without this event, and keeps them.
  Editor.on("open", () => {
    back.length = 0;
    ahead.length = 0;
    press = null;
    hideTip();
    // the bookmarks of another revision go; a reading already asked for this one stays awaited
    if (marks && marks.revision !== revision()) marks = null;
    folded.clear();
    autoTab = !!Editor.state.doc;
    setTab("pages", false);  // step 67: a document opens on « Pages »
    drawMarks();
    loadMarks();
    drawNav();
  });

  Editor.on("change", () => {
    const rev = revision();
    if (rev !== seenRevision) {
      seenRevision = rev;
      reset();
      // the links of the pages shown first, before the bookmarks: the engine serves the calls of
      // an opening one at a time, and a hover of the page shown waits for them (B10)
      prefetch();
      if (!marks) drawMarks();
      loadMarks();
    }
    if (pendingPage) showPending();
    drawNav();
    markCurrent();
    requestAnimationFrame(prefetch);
    // a slot drawn again (another page count) lost its layer: drawn again from what is known
    for (const [i, entry] of links) if (entry.links) drawLayer(i);
  });

  seenRevision = revision();
  autoTab = !!Editor.state.doc;
  drawMarks();
  loadMarks();
  drawNav();
  prefetch();
})();
