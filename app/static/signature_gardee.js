/*
 * signature_gardee.js: step 48, « Signature gardée » and « Signer et dater ».
 *
 * The window « Signature » of overlay.js gets a check box « Garder cette signature pour les
 * prochaines fois ». It is never stored: unticked when nothing is kept, ticked only next to the
 * kept signature it proposes (« Utiliser cette signature »). That tick is the script's, not the
 * user's: a new signature (made for someone else, say), whatever the gesture that makes it, is
 * kept only when the user ticked the box himself (wanted()), and any gesture in the tab shown
 * takes the script's tick off the box. Nothing is kept before « Valider » of
 * the block on the page: then a ticked signature is kept by /api/signature-gardee
 * (app/routes/signature_gardee.py: the folder of the preferences of the user, nowhere else) with
 * its size on the page, added to those already kept. The kept signatures are proposed first in the
 * window, at every opening and after a restart (step 79), one thumbnail each with its name, the
 * last used first; the one « Signer et dater » would place is marked chosen, a click or the arrows
 * choose another. « Utiliser cette signature »
 * places the block of the chosen one at its last size (in the field when the window was opened by
 * « Signer ici »), still to be validated on the page, « Utiliser avec la date » the same with the
 * date of the day; « Renommer » names it in place; « Oublier cette signature » deletes its stored
 * files, after a question when the window opened with several (the next one takes its place under
 * the same button).
 *
 * « Signer et dater », under « Signature » in the panel, places a kept signature with the
 * date of the day (computed at that click) under it, in one block to validate, written as one
 * operation (one Ctrl+Z): the one the window shows chosen (current()), that is the one chosen there
 * in this tab since the last one laid or kept, else the last used; without a kept signature it says
 * how to keep one.
 *
 * Hooks of overlay.js: it calls EditorSignatureGardee.opened(dialog) once its window is shown,
 * wanted(dialog) when a signature of that window becomes a block, and validated(block) at
 * « Valider » of a block; this script places a block by EditorSignature.place(kind, data, width,
 * date), in EditorSignature.lay(), which applies first the signature still waiting on the page.
 */
(function () {
  "use strict";

  const PATH = "/api/signature-gardee";
  const KEEP = "Garder cette signature pour les prochaines fois";
  const FIRST = "premiere";  // the id of a signature alone, which the answer of its keeping leaves out
  let list = [];       // the kept signatures, the last used first
  let chosen = null;   // the id of the one chosen by the user in the window, until one is laid or kept
  let asked = 0, answered = 0;
  const boxes = new WeakMap();  // the window « Signature » -> its check box

  function api(path, opts = {}) {
    // `own`: these calls never change the document, no input in progress is asked about
    return Editor.api(path, { ...opts, own: true, quiet: true });
  }

  async function refresh() {
    const n = ++asked;
    let got = [];
    try { got = (await api(PATH + "/liste")).signatures; } catch (e) { /* nothing kept is shown */ }
    if (n < answered) return;  // a later call was answered first: its list is newer
    answered = n;
    list = got;
    syncDated();
  }
  const loaded = refresh();

  const style = document.createElement("style");
  style.textContent = `
    .sig-dlg { overflow: hidden auto; }
    .sg-kept { margin: 12px 22px 0; padding: 12px 14px; border-radius: var(--r-lg);
      box-shadow: inset 0 0 0 1px var(--line-strong); display: flex; align-items: flex-start; gap: 10px 14px; flex-wrap: wrap; }
    .sg-kept h3 { margin: 0; flex-basis: 100%; font-size: 13px; font-weight: 600; }
    /* the band: two rows of thumbnails at most, the next ones by scrolling it */
    .sg-band { flex: 1 1 220px; min-width: 0; max-height: 164px; overflow-y: auto; padding: 3px; box-sizing: border-box;
      display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 8px; }
    .sg-item { min-width: 0; }
    .sg-pick { position: relative; display: block; width: 100%; height: auto; min-height: 0; padding: 4px;
      border-radius: var(--r); background: none; box-shadow: inset 0 0 0 1px var(--line-strong); text-align: center; }
    .sg-pick[aria-checked=true] { box-shadow: inset 0 0 0 2px var(--accent); background: var(--accent-soft); }
    .sg-view { height: 44px; border-radius: 4px; background: var(--sig-pad); padding: 4px; box-sizing: border-box;
      display: flex; align-items: center; justify-content: center; }
    .sg-band.is-few .sg-view { height: 112px; }
    .sg-view img { max-width: 100%; max-height: 100%; }
    .sg-name { display: block; margin-top: 3px; font-size: 12px; line-height: 18px; overflow: hidden;
      text-overflow: ellipsis; white-space: nowrap; }
    .sg-name[hidden] { display: none; }
    .sg-pick[aria-checked=true] .sg-name { font-weight: 600; }
    /* the mark of the chosen one, never the colour alone */
    .sg-pick .ic { display: none; position: absolute; top: 6px; right: 6px; width: 14px; height: 14px; padding: 2px;
      border-radius: 50%; background: var(--accent); color: var(--accent-on); }
    .sg-pick[aria-checked=true] .ic { display: block; }
    .sg-item input { width: 100%; height: 32px; margin-top: 4px; box-sizing: border-box; }
    .sg-kept .sg-actions { display: flex; flex-direction: column; gap: 6px; }
    .sg-keep { padding-top: 6px; }
    /* every target of the window is 32 px high: the box stays drawn at 16 px, its target grows */
    .sg-keep input[type=checkbox] { height: 32px; }
    .sg-dated { margin: 6px 0 0 58px; }
    @media (max-width: 1100px) { .sg-dated { margin-left: 0; } }
  `;
  document.head.appendChild(style);

  function button(text, className, onClick) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = className;
    b.textContent = text;
    b.addEventListener("click", onClick);
    return b;
  }

  // The date of the day as the PDF gets it, DD/MM/YYYY, read from the clock of the PC now.
  function today() {
    const d = new Date();
    const two = (n) => String(n).padStart(2, "0");
    return two(d.getDate()) + "/" + two(d.getMonth() + 1) + "/" + d.getFullYear();
  }

  // The picture of a typed name, for the proposal of the window: the name drawn in its font on
  // a transparent canvas (the PDF gets the name as text, never this picture).
  function typedPicture(b) {
    const px = 120, pad = 12;
    const family = getComputedStyle(b.span).fontFamily;
    const canvas = document.createElement("canvas");
    let ctx = canvas.getContext("2d");
    ctx.font = px + "px " + family;
    canvas.width = Math.ceil(ctx.measureText(b.text).width) + 2 * pad;
    canvas.height = Math.ceil(px * b.lineHeight) + 2 * pad;
    ctx = canvas.getContext("2d");
    ctx.font = px + "px " + family;
    ctx.fillStyle = b.color;
    ctx.textBaseline = "alphabetic";
    ctx.fillText(b.text, pad, pad + px * b.font.ascender);
    return canvas.toDataURL("image/png");
  }

  // The size of the signature of the block, without the date of « Signer et dater » (DATE_SHARE
  // of overlay.js: the date takes the lower quarter).
  function size(b) {
    return { width: b.w, height: b.date ? b.h * 0.75 : b.h };
  }

  // Called by overlay.js at « Valider » of the block `b`, before it is written in the PDF.
  async function validated(b) {
    try {
      if (b.sgKept) {
        // a kept signature used again: only its last size changes, and it becomes the last used
        await api(PATH + "/taille", { json: { ...size(b), id: b.sgKept } });
        chosen = null;
        refresh();
        return;
      }
      if (!b.sgKeep) return;
      const body = size(b);
      if (b.png) Object.assign(body, { kind: "draw", png: b.png });
      else if (b.image) Object.assign(body, { kind: "image", image: b.image });
      else if (b.text && b.font) {
        Object.assign(body, { kind: "typed", text: b.text, font: b.font.id, color: b.color, png: typedPicture(b) });
      } else return;
      const kept = (await api(PATH, { json: body })).signature;
      // a second « Valider », after a refused write of the page, never adds it twice
      b.sgKept = (kept && kept.id) || FIRST;
      chosen = null;
      refresh();
      Editor.notify("success", "Signature gardée\u00a0: elle vous sera proposée la prochaine fois.");
    } catch (e) {
      Editor.notify("warning", e.code === "signature_gardee_too_many"
        ? "Vous gardez déjà 30 signatures\u00a0: oubliez-en une dans la fenêtre « Signature » pour garder celle-ci. Elle est quand même posée sur la page."
        : "La signature n'a pas pu être gardée sur ce PC. Elle est quand même posée sur la page.");
    }
  }

  // The kept signature `s` placed in a block (date: « Signer et dater »); false when it cannot be.
  async function placeKept(s, date, dialog = null) {
    if (!s || !window.EditorSignature) return false;
    const b = await window.EditorSignature.lay(() => keptBlock(s, date), dialog);
    if (b === false) return false;  // not laid, already said
    if (!b) {
      Editor.notify("error", s.kind === "typed"
        ? "La police de cette signature n'est plus installée sur ce PC\u00a0: signez de nouveau."
        : "La signature gardée n'a pas pu être reprise\u00a0: signez de nouveau.");
      return false;
    }
    b.sgKept = s.id;
    return true;
  }

  async function keptBlock(s, date) {
    try {
      if (s.kind === "image") {
        const bytes = Uint8Array.from(atob(s.image.slice(s.image.indexOf(",") + 1)), (ch) => ch.charCodeAt(0));
        const blob = new Blob([bytes], { type: "image/" + s.format });
        const form = new FormData();
        form.append("file", blob, "signature." + (s.format === "jpeg" ? "jpg" : "png"));
        const held = await api("/api/overlay/image-file", { form });
        return await window.EditorSignature.place("image", { held }, s.width, date);
      } else if (s.kind === "typed") {
        return await window.EditorSignature.place("typed", { text: s.text, font: s.font, color: s.color }, s.width, date);
      }
      return await window.EditorSignature.place("draw", { png: s.image }, s.width, date);
    } catch (e) {
      return null;
    }
  }

  // The kept signatures of the window: one thumbnail each, the last used first, and what
  // can be done with the chosen one. Answers the section and the button that takes the focus.
  function keptSection(dialog, box) {
    let shown = list;       // the list of this window, its order kept as long as it is open
    let picked = current();
    const several = shown.length > 1;  // at the opening: each is then forgotten after a question
    let renaming = null;    // {commit} while a name is changed in place
    let forgetting = false;
    const section = document.createElement("div");
    section.className = "sg-kept";
    section.setAttribute("role", "group");
    const title = document.createElement("h3");
    const band = document.createElement("div");
    band.setAttribute("role", "radiogroup");
    band.setAttribute("aria-label", "Choisir la signature");
    const thumbOf = (s) => band.querySelector('.sg-pick[data-id="' + s.id + '"]');

    function pick(s) {
      picked = s;
      for (const p of band.querySelectorAll(".sg-pick")) {
        const on = p.dataset.id === s.id;
        p.setAttribute("aria-checked", on ? "true" : "false");
        p.tabIndex = on ? 0 : -1;
      }
    }
    // the choice of the user, which « Signer et dater » follows too
    function choose(s) {
      pick(s);
      chosen = s.id;
      syncDated();
    }

    function named(p, s) {
      p.querySelector(".sg-name").textContent = s.name;
      p.setAttribute("aria-label", s.name);
      p.title = s.name;
    }
    function thumb(s, i) {
      const p = button("", "sg-pick", () => choose(s));
      p.setAttribute("role", "radio");
      p.dataset.id = s.id;
      const view = document.createElement("span");
      view.className = "sg-view";
      const img = document.createElement("img");
      img.src = s.image;
      img.alt = "Signature gardée";
      img.draggable = false;
      view.appendChild(img);
      const name = document.createElement("span");
      name.className = "sg-name";
      p.append(view, name, Editor.icon("ok"));
      named(p, s);
      p.addEventListener("keydown", (e) => {
        const n = shown.length;
        const to = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: n - 1 }[e.key];
        if (to === undefined) return;
        e.preventDefault();
        choose(shown[(to + n) % n]);
        thumbOf(picked).focus();
      });
      const holder = document.createElement("div");
      holder.className = "sg-item";
      holder.appendChild(p);
      return holder;
    }

    function render() {
      const many = shown.length > 1;
      section.setAttribute("aria-label", many ? "Signatures gardées" : "Signature gardée");
      title.textContent = many ? "Vos signatures gardées" : "Votre signature gardée";
      band.className = "sg-band" + (shown.length < 3 ? " is-few" : "");
      band.replaceChildren(...shown.map(thumb));
      pick(picked);
    }

    async function use(date) {
      box.checked = true;  // the kept signature is the one used: the box stays ticked for it
      const laid = placeKept(picked, date, dialog);
      if (dialog.open) dialog.close();
      await laid;
    }

    function rename() {
      const s = picked, p = thumbOf(s), label = p.querySelector(".sg-name");
      const input = document.createElement("input");
      input.type = "text";
      input.maxLength = 40;
      input.value = s.name;
      input.setAttribute("aria-label", "Nom de la signature");
      let sending = false;
      function end(focus) {
        renaming = null;  // before the field goes: its blur finds nothing to do
        input.remove();
        label.hidden = false;
        if (focus) renameButton.focus();
      }
      // `left`: the field was left for something else, which keeps the focus
      async function commit(left) {
        if (sending || !renaming) return;
        const name = input.value.trim();
        if (name === s.name || (left && !name)) {
          end(!left);
          return;
        }
        if (!name) {
          Editor.notify("warning", "Saisissez un nom de 1 à 40 caractères.");
          return;
        }
        sending = true;
        try {
          await api(PATH + "/" + s.id + "/nom", { method: "PUT", json: { name } });
        } catch (e) {
          sending = false;
          Editor.notify("error", e.code === "signature_gardee_none" ? "Cette signature n'est plus gardée sur ce PC."
            : e.code === "signature_gardee_bad_request" ? "Ce nom contient un caractère invisible\u00a0: saisissez-le de nouveau."
              : "Le nom n'a pas pu être enregistré. Réessayez.");
          if (left) end(false);
          return;
        }
        s.name = name;
        named(p, s);
        end(document.activeElement === input);
        refresh();
      }
      input.addEventListener("keydown", (e) => {
        if (e.isComposing || (e.key !== "Enter" && e.key !== "Escape")) return;
        e.preventDefault();  // Échap leaves the field, not the window
        e.stopPropagation();
        if (e.key === "Enter") commit(false);
        else if (!sending) end(true);
      });
      input.addEventListener("blur", () => commit(true));
      renaming = { commit };
      label.hidden = true;
      p.after(input);
      input.focus();
      input.select();
    }

    async function forget() {
      if (forgetting) return;
      const s = picked;
      if (several && !window.confirm("Oublier la signature « " + s.name + " »\u00a0? Ses fichiers sont supprimés de ce PC.")) return;
      forgetting = true;
      try {
        await api(PATH + "/" + s.id, { method: "DELETE" });
      } catch (e) {
        if (e.code !== "signature_gardee_none") {  // already forgotten in another tab: gone all the same
          Editor.notify("error", "La signature gardée n'a pas pu être supprimée. Réessayez.");
          return;
        }
      } finally {
        forgetting = false;
      }
      if (chosen === s.id) chosen = null;
      shown = shown.filter((other) => other !== s);
      refresh();
      Editor.notify("success", "Signature oubliée\u00a0: ses fichiers sont supprimés de ce PC.");
      if (shown.length) {
        if (picked === s) picked = shown[0];
        render();
        thumbOf(picked).focus();
        return;
      }
      section.remove();
      box.checked = false;
      const tab = dialog.querySelector('[role="tab"][aria-selected="true"]');
      if (tab) tab.focus();
    }

    const useButton = button("Utiliser cette signature", "btn sm primary", () => use(null));
    const datedButton = button("Utiliser avec la date", "btn sm", () => use(today()));
    datedButton.title = "Cette signature, et la date du jour dessous";
    const renameButton = button("Renommer", "btn sm", () => { if (renaming) renaming.commit(false); else rename(); });
    // a press on it while a name is typed validates the name, as Entrée: the field keeps the focus
    renameButton.addEventListener("mousedown", (e) => { if (renaming) e.preventDefault(); });
    const forgetButton = button("Oublier cette signature", "btn sm ghost", forget);
    forgetButton.title = "Supprimer cette signature de ce PC";
    const actions = document.createElement("div");
    actions.className = "sg-actions";
    actions.append(useButton, datedButton, renameButton, forgetButton);
    section.append(title, band, actions);
    render();
    return { section, useButton };
  }

  // Called by overlay.js once its window « Signature » is shown.
  // Step 57, point 4 (48 B11): read again at every opening, never the copy of the launch: another
  // tab may have forgotten (or kept) a signature since.
  async function opened(dialog) {
    // what the box shows follows the rule of wanted(): any gesture in the tab shown (a stroke, a
    // key, a font, an ink, a button such as « Choisir une image ») begins a new signature and takes
    // the tick of the script off; the user's own tick stays. Heard at once: a stroke may come
    // before the kept signatures are read
    const mark = { box: null, byUser: false };
    let begun = false;
    const fresh = () => {
      begun = true;
      if (mark.box && !mark.byUser) mark.box.checked = false;
    };
    const panel = dialog.querySelector(".sig-panel");
    if (panel) {
      for (const type of ["input", "change"]) panel.addEventListener(type, fresh, true);
      panel.addEventListener("pointerdown", (e) => { if (e.target.closest("canvas")) fresh(); }, true);
      panel.addEventListener("click", (e) => { if (e.target.closest("button")) fresh(); }, true);
    }

    await loaded;
    await refresh();
    if (!dialog.isConnected || !dialog.open) return;
    const note = dialog.querySelector(".dlg-n");
    const tabs = dialog.querySelector(".tabs3");
    if (!note || !tabs) return;

    const row = document.createElement("div");
    row.className = "dlg-o sg-keep";
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    // Ticked by this script next to the kept signature it proposes: that tick stands for the kept
    // signature only (« Utiliser cette signature »). The rule is in wanted(): a new signature is
    // kept only when the user ticked the box himself, whatever the gesture that made it.
    box.checked = list.length > 0 && !begun;
    mark.box = box;
    label.append(box, KEEP);
    label.title = "La signature est gardée sur ce PC, dans le dossier de vos préférences, une fois validée sur la page.";
    row.appendChild(label);
    box.addEventListener("change", () => { mark.byUser = true; });
    note.before(row);
    boxes.set(dialog, mark);

    if (!list.length) return;
    const { section, useButton } = keptSection(dialog, box);
    tabs.before(section);
    section.querySelector(".sg-pick[aria-checked=true]").scrollIntoView({ block: "nearest" });
    if (!begun) useButton.focus();
  }

  // Called by overlay.js when a new signature of the window `dialog` becomes a block (whatever
  // made it: a « Valider », Entrée in the name, « Choisir une image »): kept only when the box is
  // ticked and the user ticked it, never on the tick this script gave the kept signature.
  function wanted(dialog) {
    const mark = boxes.get(dialog);
    return !!(mark && mark.byUser && mark.box.checked);
  }

  // The signature of « Signer et dater »: the one chosen in the window, else the last used.
  function current() {
    return list.find((s) => s.id === chosen) || list[0];
  }

  function syncDated() {
    const dated = document.getElementById("sg-sign-and-date");
    if (!dated) return;
    dated.title = (list.length > 1 ? "Votre signature « " + current().name + " »" : "Votre signature gardée") +
      ", et la date du jour dessous, à placer puis valider";
  }

  let dating = false;  // a « Signer et dater » on its way
  async function signAndDate(e) {
    // the second click of a double click, or one more while the first waits for a slow write: the
    // same gesture, which lays one signature
    if (!Editor.state.doc || e.detail > 1 || dating) return;
    dating = true;
    try { await layDated(); } finally { dating = false; }
  }

  async function layDated() {
    await refresh();
    if (!list.length) {
      Editor.notify("warning", "Aucune signature n'est gardée. Ouvrez « Signature », faites votre signature, " +
        "cochez « " + KEEP + " » puis validez-la sur la page\u00a0: « Signer et dater » la posera ensuite avec la date du jour.");
      return;
    }
    await placeKept(current(), today());
  }

  Editor.ready.then(() => {
    const trio = document.querySelector("#tool-signature + .trio");
    if (!trio) return;
    const dated = button("Signer et dater", "btn sm sg-dated", signAndDate);
    dated.id = "sg-sign-and-date";
    dated.disabled = !Editor.state.doc;
    trio.after(dated);
    syncDated();
    Editor.on("change", (s) => { dated.disabled = !s.doc; });
  });

  // step 58: refresh, after « Oublier la signature » of the view « Options » (here or in a tab)
  window.EditorSignatureGardee = { opened, validated, wanted, refresh };
})();
