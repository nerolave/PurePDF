/* plein_ecran.js: F11 puts the window full screen, and F11 again gives it back.
 *
 * The window goes full screen by pywebview (toggle_full_screen of app/window.py); in a tab, the
 * native API of onglets.js relays the call to the window. The state is kept at the closing
 * (keep_window, step 67): a window closed full screen opens full screen at the next launch.
 * Outside the window (a browser, the tests without it), F11 is left to the browser.
 *
 * The buttons (2026-12-26): full screen, the window has no title bar, and nothing on the screen said
 * how to leave. #fs-buttons gives back « Réduire », « Quitter le plein écran » and « Fermer PurePDF »
 * in the top right corner. They show for a few seconds when the full screen starts, then when the
 * mouse or a finger touches the top of the screen, or when Tab reaches them. Only the page of the
 * window draws them (the host of the tabs, never a frame), and never during « Présentation », whose
 * bar has its own exit. A press on them never takes the focus from the text being typed.
 */
(function () {
  "use strict";

  const native = () => window.pywebview && window.pywebview.api;

  window.addEventListener("keydown", (e) => {
    if (e.key !== "F11" || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || e.repeat) return;
    const api = native();
    if (!api || typeof api.toggle_full_screen !== "function") return;
    e.preventDefault();
    e.stopImmediatePropagation();
    Promise.resolve(api.toggle_full_screen()).then(look).catch(() => {});
  }, true);

  const inFrame = new URLSearchParams(location.hash.slice(1)).has("e34host");

  const EDGE = 5;          // px from the top that call the buttons: a second screen above lets the mouse through
  const ZONE = 48;         // px from the top where the buttons stay, on the way to them
  const TOUCH_EDGE = 14;   // px, for a finger: wider than a mouse, above the buttons of the bar of the editor
  const START_MS = 4000;   // shown when the full screen starts, or called by a finger
  const LEFT_MS = 1500;    // once the mouse left the window by its top
  const AWAY_MS = 400;     // once the mouse went back to the page

  let on = false;          // the window is full screen
  let box = null;          // #fs-buttons, drawn at the first full screen
  let timer = 0;

  const SVG_NS = "http://www.w3.org/2000/svg";
  function drawing(d) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", d);
    svg.appendChild(path);
    return svg;
  }

  function button(id, label, d, act) {
    const b = document.createElement("button");
    b.type = "button";
    b.id = id;
    b.title = label;
    b.setAttribute("aria-label", label);
    b.appendChild(drawing(d));
    b.addEventListener("click", () => {
      hide();
      b.blur();   // pressed by the keyboard: the focus must not keep them shown
      const api = native();
      if (api) Promise.resolve(act(api)).then(look).catch((e) => console.error(e));
    });
    return b;
  }

  function draw() {
    const style = document.createElement("style");
    style.id = "fs-style";
    style.textContent = `
#fs-buttons{position:fixed;top:0;right:0;z-index:80;display:flex;background:var(--float);color:var(--text);box-shadow:var(--float-shadow);border-radius:0 0 0 var(--r);overflow:hidden;opacity:0;pointer-events:none;transform:translateY(-100%);transition:transform .15s,opacity .15s}
#fs-buttons.fs-shown, #fs-buttons:focus-within{opacity:1;pointer-events:auto;transform:none}
#fs-buttons[hidden]{display:none}
#fs-buttons button{width:46px;height:34px;min-height:0;padding:0;display:inline-flex;align-items:center;justify-content:center;border-radius:0;background:none;box-shadow:none;color:inherit}
#fs-buttons button:hover{background:var(--chrome-2)}
#fs-buttons #fs-close:hover{background:var(--danger);color:var(--float)}
#fs-buttons button:focus-visible{outline:2px solid var(--accent);outline-offset:-3px}
#fs-buttons svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
html.e81-on #fs-buttons, html.e81-host #fs-buttons{display:none}
@media (prefers-reduced-motion:reduce){#fs-buttons{transition:none}}
@media print{#fs-buttons{display:none}}
`;
    document.head.appendChild(style);
    box = document.createElement("div");
    box.id = "fs-buttons";
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", "Fenêtre");
    box.append(
      button("fs-minimize", "Réduire", "M5 12h14", (api) => api.minimize_window()),
      button("fs-leave", "Quitter le plein écran (F11)", "M5 9h10v10H5zM9 9V5h10v10h-4", (api) => api.toggle_full_screen()),
      button("fs-close", "Fermer PurePDF (Alt+F4)", "M6 6l12 12M18 6L6 18", (api) => api.ask_close()));
    // a press here never takes the focus from the text being typed
    box.addEventListener("mousedown", (e) => e.preventDefault());
    document.body.appendChild(box);
  }

  function hide() {
    clearTimeout(timer);
    timer = 0;
    if (box) box.classList.remove("fs-shown");
  }

  // shown until the mouse goes away, or for `ms`
  function show(ms) {
    clearTimeout(timer);
    timer = ms ? setTimeout(hide, ms) : 0;
    box.classList.add("fs-shown");
  }

  // the window tells whether it is full screen: the page alone cannot (a maximized window with a
  // hidden taskbar covers its screen too)
  async function look() {
    const api = native();
    if (inFrame || !api || typeof api.is_full_screen !== "function") return;
    const now = (await api.is_full_screen()) === true;
    if (now === on) return;
    on = now;
    if (!on) { hide(); box.hidden = true; return; }
    if (!box) draw();
    box.hidden = false;
    show(START_MS);
  }

  if (inFrame) return;

  function onMouse(e) {
    if (!on || e.buttons || e.pointerType === "touch") return;   // a drag (a selection, a block moved) calls nothing
    if (e.clientY <= EDGE) { show(0); return; }
    if (!box.classList.contains("fs-shown")) return;
    // the page of a tab says nothing more to this one once the mouse is in its frame
    const away = e.clientY > ZONE || (e.target && e.target.tagName === "IFRAME");
    if (!away) { clearTimeout(timer); timer = 0; } else if (!timer) timer = setTimeout(hide, AWAY_MS);
  }
  window.addEventListener("pointermove", onMouse, true);
  window.addEventListener("pointerover", onMouse, true);
  window.addEventListener("pointerout", (e) => {
    if (!on || e.relatedTarget || e.buttons || e.pointerType === "touch") return;   // only a mouse that leaves the window
    if (e.clientY <= EDGE) show(LEFT_MS);
    else if (box.classList.contains("fs-shown") && !timer) timer = setTimeout(hide, AWAY_MS);
  }, true);

  window.addEventListener("pointerdown", (e) => {
    if (!on || e.pointerType !== "touch" || box.contains(e.target)) return;
    if (e.clientY <= TOUCH_EDGE) show(START_MS); else hide();
  }, true);

  // every way in or out (F11, « Présentation », the start of the window) changes the size of the page
  let settle = 0;
  window.addEventListener("resize", () => { clearTimeout(settle); settle = setTimeout(() => look().catch(() => {}), 150); });
  window.addEventListener("pywebviewready", () => look().catch(() => {}));
  look().catch(() => {});
})();
