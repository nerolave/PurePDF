/*
 * apropos.js: the panel « À Propos » (step 15).
 *
 * The utility button #btn-about of the rail (app/static/index.html, beside « Thème » and
 * « Panneau ») opens a view of the panel by Editor.showPanelView, titled « À Propos », with
 * five sections in this order: « Version » (the current version, then the dated history),
 * « Créateur », « Confidentialité », « Raccourcis clavier », « Mentions techniques et
 * licences ». Every text comes from GET /api/apropos (app/routes/apropos.py, which reads
 * app/versions.py): the page keeps no copy of them. A second click on the button, its back
 * button, or a click on a task ends the view; the panel then gets back its task and state.
 * The view opens with or without a document. Nothing here calls the network: step 77
 * (mise_a_jour.js) puts its box under the logo and its search in « Version », through the
 * events editor:about-top and editor:about-version.
 */
(function () {
  "use strict";

  const button = document.getElementById("btn-about");
  if (!button) return;
  let handle = null;
  let pending = false;   // a click while the data is on its way opens nothing more

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function section(body, id, title) {
    const box = el("section", "about-sec");
    box.setAttribute("aria-labelledby", id);
    const h = el("h3", "cap sec", title);
    h.id = id;
    box.appendChild(h);
    body.appendChild(box);
    return box;
  }

  function list(items) {
    const ul = el("ul", "about-list");
    for (const text of items) ul.appendChild(el("li", "", text));
    return ul;
  }

  function render(body, data) {
    body.classList.add("about");
    const logo = el("img", "about-logo");
    logo.src = "/static/logo.png";
    logo.alt = "PurePDF";
    body.appendChild(logo);
    // step 77: mise_a_jour.js puts its box right under the logo, which stays at the head (step 76,
    // defect B16 of step 77): a newer version, its download, its installation
    document.dispatchEvent(new CustomEvent("editor:about-top", { detail: body }));
    const version = section(body, "about-version", "Version");
    const current = el("p", "about-current");
    current.append("Version ", el("strong", "", data.version));
    current.lastChild.id = "about-current-version";
    version.appendChild(current);
    // step 77: mise_a_jour.js adds « Rechercher une mise à jour » under the version in place
    document.dispatchEvent(new CustomEvent("editor:about-version", { detail: version }));
    const history = el("ol", "about-history");
    history.setAttribute("aria-label", "Historique des versions");
    for (const entry of data.history) {
      const item = el("li", "about-entry");
      item.dataset.version = entry.version;
      const head = el("p", "about-entry-h");
      head.append(el("strong", "", entry.version), " ");
      const date = el("time", "about-date", entry.date);
      date.dateTime = entry.date;
      head.appendChild(date);
      item.append(head, list(entry.changes));
      history.appendChild(item);
    }
    version.appendChild(history);

    section(body, "about-creator", "Créateur").appendChild(el("p", "about-name", data.creator));
    const privacy = section(body, "about-privacy", "Confidentialité");
    privacy.appendChild(list(data.privacy));
    // step 52: secours.js adds « Ouvrir le journal » and « Effacer le journal » to this section
    document.dispatchEvent(new CustomEvent("editor:about-privacy", { detail: privacy }));

    const keys = el("dl", "about-keys");
    for (const s of data.shortcuts) {
      const dt = el("dt");
      dt.appendChild(el("kbd", "", s.keys));
      keys.append(dt, el("dd", "", s.action));
    }
    section(body, "about-shortcuts", "Raccourcis clavier").appendChild(keys);
    section(body, "about-licenses", "Mentions techniques et licences").appendChild(list(data.licenses));
  }

  const frame = document.getElementById("app-frame");
  const panelShown = () => !frame || frame.dataset.volet !== "ferme";

  // The button follows what is seen: on while the view is in place and the panel shows it.
  // Every end of the view (back, a task, another view) clears handle through onBack; the panel
  // hidden or shown again (rail, "Fermer le panneau", any other way) is read on the frame.
  function mark() {
    const on = !!handle && panelShown();
    button.classList.toggle("is-on", on);
    button.setAttribute("aria-expanded", on ? "true" : "false");
  }

  async function open() {
    if (pending) return;
    pending = true;
    let data;
    try {
      data = await Editor.api("/api/apropos");
    } catch (e) {
      return;   // Editor.api already said why
    } finally {
      pending = false;
    }
    const view = Editor.showPanelView({
      title: "À propos",
      hint: "Version, créateur et références utiles",
      onBack: () => { if (handle === view) { handle = null; mark(); } },
      render: (body) => render(body, data),
    });
    if (!view) return;   // the view in place refused to leave
    handle = view;
    mark();
  }

  button.addEventListener("click", () => {
    if (handle && !panelShown()) {
      // the view is still in place behind the hidden panel: the click shows it, as the
      // button of the rail does, and ends nothing
      Editor.setPanelOpen(true);  // step 67: no button of the rail any more
      mark();
      return;
    }
    if (handle) {
      const view = handle;
      handle = null;
      mark();
      view.close();
      return;
    }
    open();
  });
  // Échap, from the view or from nowhere in particular; a dialog, a tool or a field has it first
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || e.defaultPrevented || !handle || !panelShown()) return;
    if (document.querySelector("dialog[open]")) return;
    const at = document.activeElement;
    if (at && at !== document.body && at !== button && !(frame && frame.contains(at) && at.closest("#panel-slot, #task-panel, aside"))) return;
    e.preventDefault();
    button.click();
    button.focus();
  });
  if (frame) new MutationObserver(mark).observe(frame, { attributes: true, attributeFilter: ["data-volet"] });
  mark();
})();
