/* main.js: the tool « Main » of the top bar (step 67, point 4).
 *
 * The button #btn-main, icon of a hand, sits after « Sélectionner » and shows while a document is
 * open. Pressed, it shows the pill of the tool (Editor.showToolPill, one tool at a time): « Quitter »,
 * Échap, « Sélectionner » or any other tool make it leave. While it is in use, a press then a drag
 * on the page area scrolls the document both ways, as a hand pushes a sheet: nothing is selected,
 * nothing is laid or changed, no link is followed (the press, the click and the double click never
 * reach the modules of the page). The cursor is an open hand, a closed hand during the drag; the
 * wheel and the scroll bars keep working.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const $ = (id) => document.getElementById(id);
  const viewer = $("viewer");
  const select = $("btn-select");
  if (!Editor || !viewer || !select) return;

  const SVG_NS = "http://www.w3.org/2000/svg";
  // the icon lives in its own hidden sprite, not in #icons (the set of the mock-up)
  const sprite = document.createElementNS(SVG_NS, "svg");
  sprite.setAttribute("aria-hidden", "true");
  sprite.setAttribute("style", "position:absolute;width:0;height:0;overflow:hidden");
  sprite.innerHTML = '<symbol id="i-hand" viewBox="0 0 24 24"><path d="M8 12.5V6.2a1.4 1.4 0 0 1 2.8 0V11"/>' +
    '<path d="M10.8 10.5V4.9a1.4 1.4 0 0 1 2.8 0v5.6"/><path d="M13.6 10.6V6a1.4 1.4 0 0 1 2.8 0v5"/>' +
    '<path d="M16.4 11V8.6a1.4 1.4 0 0 1 2.8 0v5.2c0 3.6-2.6 6.2-6.2 6.2h-1.2c-2.2 0-3.6-.9-4.9-2.6l-2.8-3.8' +
    'a1.4 1.4 0 0 1 2.2-1.7L8 13.7"/></symbol>';
  document.body.appendChild(sprite);

  const button = document.createElement("button");
  button.type = "button";
  button.id = "btn-main";
  button.className = "tb";
  button.dataset.icon = "hand";
  button.title = "Main : cliquez puis glissez pour faire défiler le document (Échap pour quitter)";
  button.setAttribute("aria-pressed", "false");
  button.hidden = true;
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", "ic");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", "#i-hand");
  svg.appendChild(use);
  button.append(svg, document.createTextNode("Main"));
  select.after(button);

  const style = document.createElement("style");
  style.id = "main-style";
  style.textContent = `
#viewer.main-on, #viewer.main-on *{cursor:grab !important;user-select:none !important}
#viewer.main-on.main-drag, #viewer.main-on.main-drag *{cursor:grabbing !important}
#viewer.main-on{touch-action:none}
@media print{#btn-main{display:none !important}}
`;
  document.head.appendChild(style);

  let active = false;
  let pill = null;
  let drag = null;     // {id, x, y, left, top}

  function stop() {
    active = false;
    pill = null;
    drag = null;
    viewer.classList.remove("main-on", "main-drag");
    button.setAttribute("aria-pressed", "false");
  }

  function start() {
    if (!Editor.state.doc || active) return;
    pill = Editor.showToolPill({
      name: "Main",
      hint: "Cliquez puis glissez pour faire défiler le document.",
      icon: "hand",
      onQuit: stop,
    });
    if (!pill || !pill.isConnected || pill.hidden) return;  // the tool in use did not leave
    active = true;
    viewer.classList.add("main-on");
    button.setAttribute("aria-pressed", "true");
  }

  button.addEventListener("click", () => {
    if (active) Editor.quitTool();
    else start();
  });

  // the button follows « Sélectionner »: shown while a document is open
  function sync() {
    const open = !!Editor.state.doc;
    if (button.hidden !== !open) button.hidden = !open;
    if (!open && active) Editor.quitTool();
  }
  Editor.on("change", sync);
  Editor.on("open", sync);
  sync();

  // On the page area, inside its scroll bars: a press of the left button is the hand's.
  function onPage(e) {
    if (!active || !(e.target instanceof Node) || !viewer.contains(e.target)) return false;
    // step 89: in « Présentation », presentation.js drags the page and points the laser
    if (document.documentElement.classList.contains("e81-on")) return false;
    // step 99-notes: the comments beside the page are read and moved, not the page
    if (e.target instanceof Element && e.target.closest(".marge-layer")) return false;
    const r = viewer.getBoundingClientRect();
    return e.clientX < r.left + viewer.clientLeft + viewer.clientWidth &&
      e.clientY < r.top + viewer.clientTop + viewer.clientHeight;
  }

  function swallow(e) {
    e.preventDefault();
    e.stopImmediatePropagation();
  }

  // window, capture: before every module of the page (they listen on the document or below)
  window.addEventListener("pointerdown", (e) => {
    if (!onPage(e)) return;
    swallow(e);
    // step 72: a second finger stops the drag of the first, the two fingers pinch (finition.js)
    if (drag && e.pointerType === "touch" && e.pointerId !== drag.id) {
      drag = null;
      viewer.classList.remove("main-drag");
      return;
    }
    if (e.button !== 0 || (e.pointerType === "touch" && !e.isPrimary)) return;
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY, left: viewer.scrollLeft, top: viewer.scrollTop };
    viewer.classList.add("main-drag");
    try { viewer.setPointerCapture(e.pointerId); } catch (error) { /* the pointer already left */ }
  }, true);
  window.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    swallow(e);
    viewer.scrollLeft = drag.left - (e.clientX - drag.x);
    viewer.scrollTop = drag.top - (e.clientY - drag.y);
  }, true);
  const release = (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    swallow(e);
    drag = null;
    viewer.classList.remove("main-drag");
    try { viewer.releasePointerCapture(e.pointerId); } catch (error) { /* already released */ }
  };
  window.addEventListener("pointerup", release, true);
  window.addEventListener("pointercancel", release, true);
  for (const type of ["mousedown", "mouseup", "click", "dblclick", "auxclick", "contextmenu", "selectstart", "dragstart"]) {
    window.addEventListener(type, (e) => { if (onPage(e)) swallow(e); }, true);
  }
})();

/* Step 71: the finger. One rule for every gesture that drags: on the page area, a touch whose
 * press a module of the page takes (its mousedown is cancelled, as every drag of the editor does to stop the native
 * drag and selection) is that module's, as a mouse would be: the browser does not scroll for it,
 * and its moves and its lift reach the page as mousemove and mouseup, then a click, the events the
 * modules already listen to. A touch that no module takes stays the browser's: it scrolls the page
 * and the panes, and a tap keeps its effect (only the mousedown the browser sends after a tap is
 * dropped, the press having already been told). A touch told but not taken owes the page its
 * mouseup, whatever module its mousedown armed (a lasso, a press on a link): when it becomes a
 * scroll (pointercancel), at once, where the finger went; at its lift, the browser's own mouseup
 * of the tap closes it, or the bridge does if none comes. The mouse goes through none of this. Registered
 * after the hand above: with « Main » in use, the press never reaches it (its own pointer drag,
 * the page area marked touch-action:none).
 */
(function () {
  "use strict";

  const TAP_WINDOW = 1000;   // ms after a lift during which a mousedown of the browser is the tap's
  let finger = null;         // {id, down, last} of a touch taken by a module of the page
  let told = 0;              // time of the lift of a touch told to the page but not taken
  const TAP_SLOP = 15;       // px: a finger lifted farther from its press makes no tap of the browser
  let open = null;           // {id, at, x0, y0, x, y, sx, sy, timer} a touch told, not taken, owing its mouseup
  let closed = 0;            // time the bridge gave that mouseup: the browser's own is then dropped
  // B03: the bridge counts the taps as the browser counts the clicks, since it tells every press
  // (the browser's own mousedown is dropped or never sent): a press within DOUBLE_WINDOW of the
  // previous tap and near it goes on its count, told in `detail` of its mousedown, mouseup and
  // click, with a dblclick after the second click; anything else starts again at 1
  const DOUBLE_WINDOW = 500; // ms between two presses, the double click time of Windows
  const DOUBLE_SLOP = 25;    // px between two presses of a finger that make one double tap
  let taps = null;           // {at, x, y, n} of the last press of a finger that ended as a tap
  let count = 1;             // the count of the touch in progress

  function mouse(type, e, target, buttons, noTap) {
    const ev = new MouseEvent(type, {
      bubbles: true, cancelable: true, composed: true, view: window, detail: count,
      clientX: e.clientX, clientY: e.clientY, screenX: e.screenX, screenY: e.screenY,
      button: 0, buttons, ctrlKey: e.ctrlKey, shiftKey: e.shiftKey, altKey: e.altKey, metaKey: e.metaKey,
    });
    // a module that leaves a gesture to the scroll of the finger (selection.js off the words) reads it
    Object.defineProperty(ev, "byFinger", { value: true });
    // the mouseup of a touch the browser made no tap of (a scroll, a slide, a long press): it ends
    // what the press armed and is no click, whatever its distance to the press
    if (noTap) Object.defineProperty(ev, "noTap", { value: true });
    (target && target.isConnected ? target : document).dispatchEvent(ev);
    return ev;
  }

  function under(e) {
    return document.elementFromPoint(e.clientX, e.clientY) || document;
  }

  // the mouseup a told touch owes when the browser makes no tap of it: at the last place of the
  // finger, marked noTap (a link is not followed, a lasso without move chooses nothing)
  function close() {
    const o = open;
    if (!o) return;
    open = null;
    clearTimeout(o.timer);
    closed = Date.now();
    const at = { clientX: o.x, clientY: o.y, screenX: o.sx, screenY: o.sy };
    mouse("mouseup", at, document.elementFromPoint(o.x, o.y) || o.at, 0, true);
  }

  function follow(id, x, y, sx, sy) {
    if (!open || id !== open.id) return;
    Object.assign(open, { x, y, sx, sy });
  }

  // Step 72: a second finger makes of the touch a pinch (finition.js zooms), never a gesture of a
  // module. The gesture of the first finger is given up: the module gets a mousemove back to the
  // press then a mouseup there, marked noTap, and no click, so that it lays, moves and selects
  // nothing; the later moves and lift of the first finger reach no module.
  // A touch told but not taken (a lasso, a press on a link) is closed the same way, at its press.
  // A module ends such a gesture on its noTap mouseup with no effect (liens.js, formprep.js: B01; caviarder.js: B05).
  function giveUp() {
    if (open) Object.assign(open, { x: open.x0, y: open.y0 });
    close();
    const f = finger;
    finger = null;
    taps = null;
    if (!f) return;
    mouse("mousemove", f.at, f.down, 1);
    mouse("mouseup", f.at, f.down, 0, true);
  }

  window.addEventListener("pointerdown", (e) => {
    // a second finger: giveUp closes a told touch itself, at its press
    if (e.pointerType === "touch" && !e.isPrimary) { giveUp(); return; }
    close();   // a new press, of a finger or of the mouse, finds no module armed by an old touch
    if (e.pointerType !== "touch") { taps = null; return; }   // the mouse counts its own clicks
    if (!e.isPrimary || e.button !== 0 || finger) return;
    told = 0;
    const now = Date.now();
    const again = taps && now - taps.at <= DOUBLE_WINDOW &&
      Math.hypot(e.clientX - taps.x, e.clientY - taps.y) <= DOUBLE_SLOP;
    count = again ? taps.n + 1 : 1;
    // a tap until its lift says otherwise (a slide, a scroll or a long press ends the count)
    taps = { at: now, x: e.clientX, y: e.clientY, n: count, id: e.pointerId };
    // the page area only, where the gestures that drag live: the bars and panes keep the finger
    // of the browser (their buttons and lists scroll and tap as ever)
    // the element under the point, as for a mouse: Chromium aims a touch at the nearest element
    // that listens (a handle beside the field pressed), which a slide must not follow
    const target = document.elementFromPoint(e.clientX, e.clientY) || e.target;
    const area = document.getElementById("viewer");
    if (!area || !(target instanceof Node) || !area.contains(target)) return;
    const down = mouse("mousedown", e, target, 1);
    if (down.defaultPrevented) {
      finger = { id: e.pointerId, down: target, last: target,
        at: { clientX: e.clientX, clientY: e.clientY, screenX: e.screenX, screenY: e.screenY } };
    }
    else {
      told = -1;   // told, its tap still to come
      open = { id: e.pointerId, at: target, x0: e.clientX, y0: e.clientY,
        x: e.clientX, y: e.clientY, sx: e.screenX, sy: e.screenY, timer: 0 };
    }
  }, true);

  window.addEventListener("pointermove", (e) => {
    follow(e.pointerId, e.clientX, e.clientY, e.screenX, e.screenY);
    if (!finger || e.pointerId !== finger.id) return;
    finger.last = under(e);
    mouse("mousemove", e, finger.last, 1);
  }, true);

  function lift(e) {
    if (e.pointerType === "touch" && told < 0) told = Date.now();
    if (taps && e.pointerId === taps.id && (e.type === "pointercancel" ||
        Math.hypot(e.clientX - taps.x, e.clientY - taps.y) > TAP_SLOP)) taps = null;
    if (open && e.pointerId === open.id) {
      if (e.type === "pointercancel") close();
      else {
        follow(e.pointerId, e.clientX, e.clientY, e.screenX, e.screenY);
        // moved: no tap will come, the mouseup is due now; else the tap's own mouseup closes it,
        // with a bound for a press that makes no tap (a long press)
        if (Math.hypot(open.x - open.x0, open.y - open.y0) > TAP_SLOP) close();
        else {
          open.id = null;
          open.timer = setTimeout(close, TAP_WINDOW);
        }
      }
    }
    if (!finger || e.pointerId !== finger.id) return;
    const f = finger;
    finger = null;
    const at = e.type === "pointercancel" ? f.last : under(e);
    mouse("mouseup", e, at, 0);
    if (e.type === "pointercancel") return;
    // the click of a mouse: on the nearest element that holds both the press and the lift
    let common = f.down && f.down.isConnected ? f.down : null;
    while (common && at instanceof Node && !common.contains(at)) common = common.parentNode;
    if (common && common !== document) {
      mouse("click", e, common, 0);
      // the browser's dblclick: after the second click of a count, on the same element
      if (count === 2) mouse("dblclick", e, common, 0);
    }
  }
  window.addEventListener("pointerup", lift, true);
  window.addEventListener("pointercancel", lift, true);

  // a touch taken: no scroll, no zoom, and none of the mouse events the browser would add
  const hold = (e) => { if (finger && e.cancelable) e.preventDefault(); };
  window.addEventListener("touchstart", hold, { capture: true, passive: false });
  window.addEventListener("touchmove", hold, { capture: true, passive: false });
  // the finger of a touch told goes on after its pointer events stop (the browser scrolls)
  window.addEventListener("touchmove", (e) => {
    const t = e.changedTouches[0];
    if (open && open.id !== null && t) follow(open.id, t.clientX, t.clientY, t.screenX, t.screenY);
  }, { capture: true, passive: true });

  // the mousedown of a tap not taken: already told at the press
  window.addEventListener("mousedown", (e) => {
    if (!e.isTrusted || told === 0) return;
    const caps = e.sourceCapabilities;
    const fromTouch = caps ? caps.firesTouchEvents : (told < 0 || Date.now() - told < TAP_WINDOW);
    if (!fromTouch) return;
    told = 0;
    e.stopImmediatePropagation();
  }, true);

  // the mouseup of a tap told: the browser's closes the touch; after the bridge's, it is dropped
  window.addEventListener("mouseup", (e) => {
    if (!e.isTrusted) return;
    const caps = e.sourceCapabilities;
    if (caps && !caps.firesTouchEvents) return;
    if (open && open.id === null) {
      clearTimeout(open.timer);
      open = null;
      return;
    }
    if (closed && Date.now() - closed < TAP_WINDOW && (caps || Date.now() - told < TAP_WINDOW)) {
      closed = 0;
      e.stopImmediatePropagation();
    }
  }, true);
})();
