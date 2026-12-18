/* plein_ecran.js: F11 puts the window full screen, and F11 again gives it back.
 *
 * The window goes full screen by pywebview (toggle_full_screen of app/window.py); in a tab, the
 * native API of onglets.js relays the call to the window. The state is kept at the closing
 * (keep_window, step 67): a window closed full screen opens full screen at the next launch.
 * Outside the window (a browser, the tests without it), F11 is left to the browser.
 */
(function () {
  "use strict";

  window.addEventListener("keydown", (e) => {
    if (e.key !== "F11" || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || e.repeat) return;
    const api = window.pywebview && window.pywebview.api;
    if (!api || typeof api.toggle_full_screen !== "function") return;
    e.preventDefault();
    e.stopImmediatePropagation();
    Promise.resolve(api.toggle_full_screen()).catch(() => {});
  }, true);
})();
