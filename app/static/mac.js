// Step 37: on a Mac, the Cmd key does what Ctrl does, and the tooltips show ⌘ instead of Ctrl.
//
// The server loads every script of app/static, so this one checks the platform itself and does
// nothing elsewhere: WebKit on macOS (the window of pywebview) says "MacIntel" in navigator.platform,
// on an Apple processor too. The scripts of the page read e.ctrlKey; rather than a listener, which
// would come after the listeners registered before it, the getter of ctrlKey is redefined on the
// prototypes of the keyboard and mouse events (wheel and pointer events inherit the latter): an
// event with Cmd down reads ctrlKey true, for every listener, whatever the order of the scripts.
// metaKey is left as it is, so the scripts that already read (ctrlKey || metaKey) see no change.
(() => {
  "use strict";
  if (!/^mac/i.test(navigator.platform || "")) return;

  window.Editor = window.Editor || {};
  window.Editor.mac = true;
  document.documentElement.classList.add("mac");

  for (const proto of [KeyboardEvent.prototype, MouseEvent.prototype]) {
    const own = Object.getOwnPropertyDescriptor(proto, "ctrlKey");
    if (!own || !own.get) continue;
    const read = own.get;
    Object.defineProperty(proto, "ctrlKey", {
      configurable: true,
      enumerable: own.enumerable,
      get() { return read.call(this) || this.metaKey; },
    });
  }

  // Printing (B09). pywebview on macOS answers window.print() later: a message to the native side,
  // which then runs the print operation of the web view, after print.js has removed its print view
  // (#print-view, removed as soon as window.print() returns): blank sheets. On a Mac the removal of
  // that view waits for the next click or key of the user once the print sheet is gone, at most ten
  // minutes ("afterprint" is not waited for: nothing here proves WebKit sends it after the rendering). The view stays hidden on screen meanwhile (app.css shows it in
  // print media only), and a new print view takes the place of a held one at once.
  const HOLD_MAX = 10 * 60 * 1000;
  let held = null;
  const release = () => {
    if (!held) return;
    const view = held;
    held = null;
    clearTimeout(view.e37Timer);
    for (const [type, fn] of view.e37Listeners) window.removeEventListener(type, fn, true);
    realRemove.call(view);
  };
  const realRemove = Element.prototype.remove;
  Element.prototype.remove = function () {
    if (this.id !== "print-view" || !this.isConnected) return realRemove.call(this);
    if (this === held) return release();  // print.js removes the old view before a new print
    release();
    held = this;
    const since = Date.now();
    const later = () => { if (Date.now() - since > 1000) release(); };
    this.e37Listeners = [["pointerdown", later], ["keydown", later]];
    for (const [type, fn] of this.e37Listeners) window.addEventListener(type, fn, true);
    this.e37Timer = setTimeout(release, HOLD_MAX);
  };
  new MutationObserver((records) => {
    for (const r of records) {
      for (const node of r.addedNodes) {
        if (node.nodeType === 1 && node.id === "print-view" && held && node !== held) release();
      }
    }
  }).observe(document.documentElement, { subtree: true, childList: true });

  // "Ctrl+Maj+S" -> "⇧⌘S", "Ctrl+O" -> "⌘O", "Ctrl+Y" (redo) -> "⇧⌘Z", the order of macOS menus;
  // "Ctrl+clic" -> "⌘+clic", "Ctrl+Entrée" -> "⌘+Entrée", "Ctrl + molette" -> "⌘ + molette".
  const macText = (text) => text
    .replace(/Ctrl\+Maj\+([A-Z0-9])\b/g, "⇧⌘$1")
    .replace(/Ctrl\+Y\b/g, "⇧⌘Z")
    .replace(/Ctrl\+([A-Z0-9])\b/g, "⌘$1")
    .replace(/Ctrl(\s?)\+/g, "⌘$1+")
    .replace(/\bCtrl\b/g, "⌘");
  window.Editor.macText = macText;

  const fix = (el) => {
    const title = el.getAttribute("title");
    if (title && title.includes("Ctrl")) {
      const mac = macText(title);
      if (mac !== title) el.setAttribute("title", mac);
    }
  };
  const fixTree = (root) => {
    if (root.nodeType !== 1) return;
    fix(root);
    root.querySelectorAll("[title*='Ctrl']").forEach(fix);
  };
  fixTree(document.documentElement);
  // The scripts set titles later too (Annuler names the operation it undoes): keep them in ⌘.
  new MutationObserver((records) => {
    for (const r of records) {
      if (r.type === "attributes") fix(r.target);
      else r.addedNodes.forEach(fixTree);
    }
  }).observe(document.documentElement, { subtree: true, childList: true, attributes: true,
                                        attributeFilter: ["title"] });
})();
