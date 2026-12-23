/*
 * cocher.js: step 08, the tool "Cocher" for a form to print, whose boxes are only drawn.
 *
 * Armed by its button (group "ajouter"), each click on the page asks the server
 * (POST /api/cocher/find) for the drawn box nearest the click; a mark is shown
 * where it will go: a dot in a round box, a tick or a cross (choice of the bar) in
 * a square one, at the click when no box is near. Before writing, every mark can
 * be moved (drag, arrow keys) and removed (its button, Suppr). "Écrire les marques"
 * writes them all in one operation (POST /api/cocher/write, one Ctrl+Z).
 * Marks are kept in displayed (rotated) page points and sent in unrotated points.
 * Step 09: the commands of the tool (« Dans un carré », the count of the marks,
 * « Écrire les marques », « Fermer ») live in the pill at the top of the page
 * (Editor.showToolPill), whose « Quitter » and Échap close the tool as « Fermer ».
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const viewer = $("viewer");

  const MESSAGES = {
    invalid_input: "Cette action n'a pas abouti. Réessayez.",
    out_of_page: "Cliquez à l'intérieur de la page.",
    bad_mark: "Marque inconnue\u00a0: choisissez une coche ou une croix.",
    side_out_of_range: "La marque est trop grande ou trop petite.",
    too_many_marks: "Trop de marques à la fois\u00a0: écrivez-les en plusieurs fois.",
  };
  const KIND_TEXT = { point: "point", coche: "coche", croix: "croix" };

  const style = document.createElement("style");
  style.textContent = `
    .e08c-mark { position: absolute; z-index: 6; box-sizing: border-box; cursor: move;
      outline: 1px dashed var(--doc-accent); background: var(--doc-accent-wash); color: var(--doc-ink); }
    .e08c-mark:focus { outline: 2px solid var(--doc-accent); }
    .e08c-mark svg { display: block; width: 100%; height: 100%; pointer-events: none; }
    .e08c-remove { position: absolute; left: 100%; bottom: 100%; width: 16px; height: 16px; padding: 0;
      min-height: 0; font-size: 11px; line-height: 14px; border-radius: 8px; cursor: pointer; }
  `;
  document.head.appendChild(style);

  // ---- geometry ----------------------------------------------------------------

  function currentPage() {
    const doc = Editor.state.doc;
    return doc ? doc.pages[Editor.state.page] : null;
  }

  // The marks stay on their own page (`owner.page`) whatever page is the current one (a scroll
  // that settles on another row changes it): their place and their scale are read on the slot
  // of that page in the column, which has the box of the image of the page.
  function marksPage() {
    const doc = Editor.state.doc;
    return doc ? doc.pages[owner ? owner.page : Editor.state.page] : null;
  }

  function marksBox() {
    const n = owner ? owner.page : Editor.state.page;
    return document.querySelector('.page-slot[data-page="' + n + '"]') ||
      (n === Editor.state.page ? $("page-image") : null);
  }

  function scale() {
    const box = marksBox(), page = marksPage();
    return box && page ? box.getBoundingClientRect().width / page.width : 0;
  }

  function toUnrotated(page, x, y) {
    const [a, b, c, d, e, f] = page.derotation;
    return [a * x + c * y + e, b * x + d * y + f];
  }

  function toShown(page, x, y) {
    const [a, b, c, d, e, f] = page.derotation;
    const det = a * d - b * c;
    const u = x - e, v = y - f;
    return [(d * u - c * v) / det, (a * v - b * u) / det];
  }

  // ---- state -------------------------------------------------------------------

  let armed = false;
  let squareMark = "coche";
  let marks = [];      // {el, x, y, side, mark, shape}: x, y center in displayed points
  let owner = null;    // {page, revision} of the pending marks
  let bar = null;

  const SVG = {
    point: '<circle cx="0" cy="0" r="0.6" fill="currentColor"/>',
    coche: '<polyline points="-0.7,0.035 -0.21,0.525 0.7,-0.56" fill="none" stroke="currentColor" ' +
           'stroke-width="0.24" stroke-linecap="round" stroke-linejoin="round"/>',
    croix: '<path d="M-0.7,-0.7 L0.7,0.7 M-0.7,0.7 L0.7,-0.7" fill="none" stroke="currentColor" ' +
           'stroke-width="0.24" stroke-linecap="round"/>',
  };

  function drawMark(m) {
    m.el.querySelector("svg").innerHTML = SVG[m.mark];
    m.el.setAttribute("aria-label", "Marque à écrire\u00a0: " + KIND_TEXT[m.mark] +
      (m.shape ? (m.shape === "circle" ? " dans un rond" : " dans un carré") : " sans case"));
  }

  function place(m) {
    const img = marksBox();
    const s = scale();
    m.el.hidden = !s;
    if (!s) return;
    const size = m.side * s;
    m.el.style.width = size + "px";
    m.el.style.height = size + "px";
    m.el.style.left = img.offsetLeft + m.x * s - size / 2 + "px";
    m.el.style.top = img.offsetTop + m.y * s - size / 2 + "px";
  }

  function placeAll() {
    if (!currentPage()) return;
    for (const m of marks) place(m);
    placeBar();
  }

  function clamp(value, low, high) {
    return Math.min(Math.max(value, low), Math.max(low, high));
  }

  function moveBy(m, dx, dy) {
    const page = marksPage();
    m.x = clamp(m.x + dx, 0, page.width);
    m.y = clamp(m.y + dy, 0, page.height);
    place(m);
  }

  function removeMark(m) {
    m.el.remove();
    marks = marks.filter((other) => other !== m);
    updateBar();
  }

  function clearMarks() {
    for (const m of marks) m.el.remove();
    marks = [];
    owner = null;
    updateBar();
  }

  function addMark(found) {
    const page = currentPage();
    const [x, y] = toShown(page, found.x, found.y);
    const el = document.createElement("div");
    el.className = "e08c-mark";
    el.tabIndex = 0;
    el.setAttribute("role", "group");
    el.title = "Glisser pour déplacer, Suppr pour retirer";
    el.innerHTML = '<svg viewBox="-1 -1 2 2" aria-hidden="true"></svg>';
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "e08c-remove";
    remove.textContent = "×";
    remove.setAttribute("aria-label", "Retirer la marque");
    el.appendChild(remove);
    viewer.appendChild(el);
    const m = { el, x, y, side: found.side, mark: found.mark, shape: found.shape ? found.shape.kind : null };
    drawMark(m);
    remove.addEventListener("mousedown", (e) => e.stopPropagation());
    remove.addEventListener("click", (e) => { e.stopPropagation(); removeMark(m); });
    el.addEventListener("mousedown", (start) => {
      if (start.button !== 0) return;
      start.preventDefault();
      el.focus();
      let lastX = start.clientX, lastY = start.clientY;
      const kept = [m.x, m.y];   // the place at the press, given back to a gesture given up
      const move = (e) => {
        const s = scale();
        if (!s) return;
        moveBy(m, (e.clientX - lastX) / s, (e.clientY - lastY) / s);
        lastX = e.clientX;
        lastY = e.clientY;
      };
      const up = (e) => {
        document.removeEventListener("mousemove", move);
        document.removeEventListener("mouseup", up);
        // a gesture given up by the finger bridge (a second finger came, step 72): the mark goes
        // back to where it was, by its place kept at the press, never by the replay of the way back
        if (e.noTap && marks.includes(m)) {
          [m.x, m.y] = kept;
          place(m);
        }
      };
      document.addEventListener("mousemove", move);
      document.addEventListener("mouseup", up);
    });
    el.addEventListener("keydown", (e) => {
      const step = e.shiftKey ? 5 : 1;
      const arrows = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
      if (e.key === "Delete" || e.key === "Backspace") {
        e.preventDefault();
        e.stopPropagation();
        removeMark(m);
      } else if (arrows[e.key]) {
        e.preventDefault();
        moveBy(m, ...arrows[e.key]);
      }
    });
    marks.push(m);
    if (!owner) owner = { page: Editor.state.page, revision: Editor.state.doc.revision };
    place(m);
    updateBar();
    return m;
  }

  // ---- the bar -----------------------------------------------------------------

  function buildBar() {
    const label = document.createElement("label");
    label.className = "pill-field";
    // « Dans un carré » and « les marques » go when the pill shortens its labels (core.js fitToolPill)
    label.appendChild(document.createElement("span")).className = "ctx-long";
    label.firstChild.textContent = "Dans un carré";
    const select = document.createElement("select");
    select.setAttribute("aria-label", "Marque dans un carré");
    for (const [value, text] of [["coche", "Coche"], ["croix", "Croix"]]) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = text;
      select.appendChild(option);
    }
    select.value = squareMark;
    select.addEventListener("change", () => {
      squareMark = select.value;
      for (const m of marks) {
        if (m.mark !== "point") {
          m.mark = squareMark;
          drawMark(m);
        }
      }
    });
    label.appendChild(select);
    const count = document.createElement("span");
    count.className = "e08c-count";
    const write = document.createElement("button");
    write.type = "button";
    write.className = "pillb line";
    write.setAttribute("aria-label", "Écrire les marques");
    write.append("Écrire");
    write.appendChild(document.createElement("span")).className = "ctx-long";
    write.lastChild.textContent = " les marques";
    write.addEventListener("click", () => { writeMarks().catch(() => {}); });
    const close = document.createElement("button");
    close.type = "button";
    close.className = "pillb";
    close.textContent = "Fermer";
    close.title = "Fermer l'outil (Échap)\u00a0; les marques non écrites sont retirées";
    close.addEventListener("click", () => setArmed(false));
    // Échap is handled below (escape: false), as before the pill
    bar = Editor.showToolPill({ name: "Cocher", hint: "Cliquez sur une case dessinée", icon: "tick",
      content: [label, count, write, close], escape: false, onQuit: () => setArmed(false) });
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Outil Cocher");
    bar.count = count;
    bar.write = write;
  }

  // The pill is placed by the base, at the top of the page.
  function placeBar() {}

  function updateBar() {
    if (!bar) return;
    const n = marks.length;
    bar.count.textContent = n === 0 ? "Aucune marque" : n === 1 ? "1 marque" : n + " marques";
    bar.write.disabled = n === 0;
  }

  function setArmed(value) {
    armed = value && !!Editor.state.doc;
    button.setAttribute("aria-pressed", armed ? "true" : "false");
    if (armed && !bar) {
      buildBar();
      updateBar();
      placeBar();
    } else if (!armed) {
      if (marks.length) Editor.notify("info", "Marques non écrites retirées.");
      clearMarks();
      if (bar) Editor.hideToolPill(bar);
      bar = null;
    }
  }

  // ---- server --------------------------------------------------------------------

  async function call(path, opts) {
    try {
      return await Editor.api(path, { ...opts, handle: Object.keys(MESSAGES) });
    } catch (e) {
      if (MESSAGES[e.code]) Editor.notify("error", MESSAGES[e.code]);
      throw e;
    }
  }

  async function onClick(point) {
    // the pill of another tool took the place of this one: that tool is now the one in use
    if (armed && bar && !bar.isConnected) setArmed(false);
    if (!armed) return;
    // one write is one page: marks waiting on another page are never dropped by this click
    if (owner && marks.length && owner.page !== point.page) {
      Editor.notify("error", "Des marques attendent sur la page " + (owner.page + 1) +
        "\u00a0: écrivez-les ou retirez-les avant de cocher une autre page.");
      return;
    }
    if (owner && owner.page !== point.page) clearMarks();
    const found = await call("/api/cocher/find", { json: { page: point.page, x: point.x, y: point.y,
                                                            mark: squareMark } });
    if (!armed || point.page !== Editor.state.page) return;
    addMark(found);
    if (!found.shape) {
      Editor.notify("info", "Aucune case dessinée près du clic\u00a0: la marque est posée au point cliqué.");
    } else {
      Editor.notify("info", (found.shape.kind === "circle" ? "Rond trouvé" : "Carré trouvé") +
        "\u00a0: la marque est centrée dessus. Déplacez-la ou retirez-la, puis cliquez sur « Écrire les marques ».");
    }
  }

  // One write at a time: a double click on « Écrire les marques » finds the first write on its
  // way and does nothing (the marks are cleared only once the server has answered).
  let writingMarks = false;

  async function writeMarks() {
    if (!marks.length || !owner || writingMarks) return;
    const page = Editor.state.doc.pages[owner.page];
    const json = { page: owner.page, marks: marks.map((m) => {
      const [x, y] = toUnrotated(page, m.x, m.y);
      return { x, y, side: m.side, mark: m.mark };
    }) };
    writingMarks = true;
    try {
      await call("/api/cocher/write", { json });
    } finally {
      writingMarks = false;
    }
    const n = marks.length;
    clearMarks();
    await Editor.refresh();
    Editor.notify("success", (n === 1 ? "1 marque écrite" : n + " marques écrites") +
      " sur la page. Ctrl+Z les retire.");
  }

  const button = Editor.registerTool({ id: "cocher", label: "Cocher", group: "ajouter", onClick: () => {
    if (!Editor.state.doc) return;
    setArmed(!armed);
  }});
  button.title = "Cocher une case seulement dessinée sur un formulaire à imprimer";
  button.setAttribute("aria-pressed", "false");

  Editor.onPageClick((point) => { onClick(point).catch(() => {}); });

  // Another tool of the bar closes this one: two armed tools would both take the click.
  $("extra-tools").addEventListener("click", (e) => {
    const other = e.target.closest("button");
    if (armed && other && other !== button) setArmed(false);
  }, true);

  document.addEventListener("keydown", (e) => {
    if (!armed || e.key !== "Escape" || document.querySelector("dialog[open]")) return;
    e.preventDefault();
    setArmed(false);
  });

  // a text read by the OCR (ocr.js) moves nothing: the marks go on at the new revision
  document.addEventListener("ocr-read", (e) => {
    if (owner && owner.revision === e.detail.from) owner.revision = e.detail.to;
  });
  Editor.on("change", (state) => {
    button.disabled = !state.doc;
    if (!state.doc) { setArmed(false); return; }
    // another current page keeps the marks, on their own page; another revision drops them
    if (owner && (state.doc.revision !== owner.revision || owner.page >= state.doc.page_count)) {
      if (marks.length) Editor.notify("info", "Marques non écrites retirées\u00a0: le document a changé.");
      clearMarks();
    }
    placeAll();
  });
  button.disabled = !Editor.state.doc;
  window.addEventListener("resize", placeAll);
  viewer.addEventListener("scroll", placeBar);
})();
