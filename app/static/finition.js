/*
 * finition.js: step 08, Ctrl + mouse wheel on the displayed page zooms it.
 * One step of the zoom buttons of core.js per notch (the buttons are clicked, so
 * the steps and the bounds are theirs); the point under the mouse stays under the
 * mouse when the scrolling allows it. Ctrl + wheel never zooms the whole interface.
 */
(function () {
  "use strict";

  const viewer = document.getElementById("viewer");
  const zoomIn = document.getElementById("btn-zoom-in");
  const zoomOut = document.getElementById("btn-zoom-out");
  const NOTCH = 50;   // px of wheel delta for one step (a notch of a mouse is 100)
  let pending = 0;    // small deltas of a touchpad, summed until one step

  function stepOf(e) {
    if (e.deltaMode !== 0) return Math.sign(e.deltaY);   // lines or pages: one event, one step
    if (Math.sign(e.deltaY) !== Math.sign(pending)) pending = 0;
    pending += e.deltaY;
    if (Math.abs(pending) < NOTCH) return 0;
    const step = Math.sign(pending);
    pending = 0;
    return step;
  }

  // The .page-slot under the point (x, y) (client coordinates), or the nearest. Step 36 (B02):
  // the slots flow in rows, so the distance takes the abscissa too, not only the height.
  function slotUnder(x, y) {
    let best = null, gap = Infinity;
    for (const s of viewer.querySelectorAll(".page-slot")) {
      const r = s.getBoundingClientRect();
      if (r.top > y + gap) break;   // the rows below are farther still
      const dy = y < r.top ? r.top - y : y > r.bottom ? y - r.bottom : 0;
      const dx = x < r.left ? r.left - x : x > r.right ? x - r.right : 0;
      const d = Math.hypot(dx, dy);
      if (d < gap) { gap = d; best = s; }
      if (d === 0) break;
    }
    return best;
  }

  viewer.addEventListener("wheel", (e) => {
    if (!e.ctrlKey) return;   // without Ctrl, the wheel scrolls
    e.preventDefault();
    if (!Editor.state.doc) return;
    const step = stepOf(e);
    if (!step) return;
    // Wheel up (negative deltaY) zooms in.
    const button = step < 0 ? zoomIn : zoomOut;
    if (button.disabled) return;
    // The page under the mouse (step 12: the current page or a reading page of the column),
    // else the nearest one, else the current page.
    const img = slotUnder(e.clientX, e.clientY) || document.getElementById("page-image");
    const was = img.getBoundingClientRect();
    const before = Editor.state.zoom;
    const fx = was.width ? (e.clientX - was.left) / was.width : 0.5;
    const fy = was.height ? (e.clientY - was.top) / was.height : 0.5;
    button.click();
    if (Editor.state.zoom === before) return;
    // The places are resized at once (their style), the bitmaps follow: keep the point.
    const now = img.getBoundingClientRect();
    viewer.scrollLeft += now.left + fx * now.width - e.clientX;
    viewer.scrollTop += now.top + fy * now.height - e.clientY;
  }, { passive: false });

  // Step 72: two fingers on the page area zoom it as they part or close, within the bounds of
  // setZoom (10 % to 800 %), the point of the document between them at the start staying between
  // them, as the point under the mouse with Ctrl + wheel. The touch events of the browser, in
  // capture, before it scrolls; the page of the window never zooms itself (touch-action, app.css).
  let pinch = null;   // {ids, d0, z0, slot, page, fx, fy, x, y, frame}

  function pair(e, ids) {
    const list = Array.from(e.touches);
    if (!ids) return list.length === 2 ? list : null;
    const a = list.find((t) => t.identifier === ids[0]);
    const b = list.find((t) => t.identifier === ids[1]);
    return a && b ? [a, b] : null;
  }

  // a finger on the page area: the target of a touch stays the element it landed on, which a
  // module may have drawn again since (the field the first finger dragged, redrawn when the second
  // finger gave its drag up, B01): then the element now under the finger says
  function onViewer(t) {
    const at = t.target instanceof Node && t.target.isConnected ? t.target
      : document.elementFromPoint(t.clientX, t.clientY);
    return at instanceof Node && viewer.contains(at);
  }

  function pinchTo() {
    const p = pinch;
    if (!p) return;
    p.frame = 0;
    const zoom = Math.min(8, Math.max(0.1, p.z0 * p.d / p.d0));
    if (Math.abs(zoom - Editor.state.zoom) > 1e-4) Editor.setZoom(zoom);
    const slot = p.slot.isConnected ? p.slot
      : viewer.querySelector('.page-slot[data-page="' + p.page + '"]') || document.getElementById("page-image");
    if (!slot) return;
    const now = slot.getBoundingClientRect();
    viewer.scrollLeft += now.left + p.fx * now.width - p.x;
    viewer.scrollTop += now.top + p.fy * now.height - p.y;
  }

  window.addEventListener("touchstart", (e) => {
    const two = pair(e);
    if (!two) { if (e.touches.length > 2) pinch = null; return; }
    if (!Editor.state.doc || !two.every(onViewer)) return;
    if (e.cancelable) e.preventDefault();
    const [a, b] = two;
    const x = (a.clientX + b.clientX) / 2, y = (a.clientY + b.clientY) / 2;
    const slot = slotUnder(x, y) || document.getElementById("page-image");
    if (!slot) return;
    const was = slot.getBoundingClientRect();
    const d = Math.max(1, Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY));
    pinch = { ids: [a.identifier, b.identifier], d0: d, d, z0: Editor.state.zoom, slot,
      page: slot.dataset ? slot.dataset.page : null, x, y, frame: 0,
      fx: was.width ? (x - was.left) / was.width : 0.5, fy: was.height ? (y - was.top) / was.height : 0.5 };
  }, { capture: true, passive: false });

  window.addEventListener("touchmove", (e) => {
    if (!pinch) return;
    const two = pair(e, pinch.ids);
    if (!two) return;
    if (e.cancelable) e.preventDefault();
    const [a, b] = two;
    pinch.d = Math.max(1, Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY));
    pinch.x = (a.clientX + b.clientX) / 2;
    pinch.y = (a.clientY + b.clientY) / 2;
    if (!pinch.frame) pinch.frame = requestAnimationFrame(pinchTo);
  }, { capture: true, passive: false });

  const pinchEnd = (e) => {
    if (!pinch || pair(e, pinch.ids)) return;
    if (pinch.frame) { cancelAnimationFrame(pinch.frame); pinchTo(); }
    pinch = null;
  };
  window.addEventListener("touchend", pinchEnd, true);
  window.addEventListener("touchcancel", pinchEnd, true);

  // Elsewhere in the page, Ctrl + wheel does nothing: the interface keeps its size.
  window.addEventListener("wheel", (e) => {
    if (e.ctrlKey) e.preventDefault();
  }, { passive: false });
})();
