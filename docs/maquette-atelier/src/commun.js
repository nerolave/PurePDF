/*
 * Shared script of the two mock-ups. No network, no dependency.
 * The state comes from the hash: #principal, #edition, #formulaire, #signature, #menu
 * (and #structure in B), with options such as &z=0.8 (zoom), &tab=corriger, &mode=convertir,
 * &theme=clair, &volet=ferme. STATES is defined by each mock-up before this script.
 */
(function () {
  "use strict";
  var app = document.querySelector(".stage");
  var parts = location.hash.slice(1).split("&").filter(Boolean);
  var opt = {};
  var name = "principal";
  parts.forEach(function (p) {
    var i = p.indexOf("=");
    if (i < 0) name = p; else opt[p.slice(0, i)] = decodeURIComponent(p.slice(i + 1));
  });
  if (!STATES[name]) name = "principal";
  var st = STATES[name];
  var k;
  for (k in st) app.dataset[k] = st[k];
  for (k in opt) app.dataset[k] = opt[k];
  app.dataset.state = name;

  var z = parseFloat(app.dataset.z || "1.25");
  app.style.setProperty("--z", String(z));
  document.querySelectorAll("[data-zoom-label]").forEach(function (e) {
    e.textContent = Math.round(z * 100) + " %";
  });
  document.querySelectorAll("[data-page-label]").forEach(function (e) {
    e.textContent = app.dataset.page;
  });

  // Thumbnails of pages 1 and 3 are true miniatures of the drawn pages.
  document.querySelectorAll(".sheet[data-clone]").forEach(function (sheet) {
    var src = document.querySelector('.page-wrap > .paper[data-page="' + sheet.dataset.clone + '"]');
    if (!src) return;
    var copy = src.cloneNode(true);
    copy.classList.add("mini");
    copy.querySelectorAll(".is-edit, .is-hover").forEach(function (e) { e.classList.remove("is-edit", "is-hover"); });
    copy.querySelectorAll(".focus").forEach(function (e) { e.classList.remove("focus"); });
    sheet.appendChild(copy);
  });

  var sel = (app.dataset.sel || app.dataset.page).split(",");
  document.querySelectorAll(".thumb").forEach(function (t) {
    t.classList.toggle("is-sel", sel.indexOf(t.dataset.n) >= 0);
    t.classList.toggle("is-cur", t.dataset.n === app.dataset.page);
    t.setAttribute("aria-current", sel.indexOf(t.dataset.n) >= 0 ? "true" : "false");
  });

  // data-when="key:a|b key2:c" shows an element; data-on="key:a" marks it active.
  function matches(cond) {
    return cond.split(" ").every(function (c) {
      var i = c.indexOf(":");
      return c.slice(i + 1).split("|").indexOf(app.dataset[c.slice(0, i)] || "") >= 0;
    });
  }
  function sync() {
    document.querySelectorAll("[data-when]").forEach(function (el) { el.toggleAttribute("hidden", !matches(el.dataset.when)); });
    document.querySelectorAll("[data-on]").forEach(function (el) {
      var on = matches(el.dataset.on);
      el.classList.toggle("is-on", on);
      if (el.hasAttribute("aria-pressed")) el.setAttribute("aria-pressed", on ? "true" : "false");
      if (el.getAttribute("role") === "tab") el.setAttribute("aria-selected", on ? "true" : "false");
    });
    if (window.afterSync) window.afterSync(app);
  }
  document.addEventListener("click", function (e) {
    var el = e.target.closest("[data-set]");
    if (!el) return;
    el.dataset.set.split(" ").forEach(function (c) {
      var i = c.indexOf(":");
      var key = c.slice(0, i), value = c.slice(i + 1);
      if (value.indexOf("~") === 0) {            // "~x|y": toggle between two values
        var two = value.slice(1).split("|");
        value = app.dataset[key] === two[0] ? two[1] : two[0];
      }
      app.dataset[key] = value;
    });
    sync();
  });
  window.addEventListener("resize", sync);
  sync();
  document.documentElement.dataset.ready = "1";
})();
