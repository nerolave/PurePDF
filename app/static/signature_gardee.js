/*
 * signature_gardee.js: step 48, « Signature gardée » and « Signer et dater »; step 96, « Ma date
 * manuscrite ».
 *
 * In the frame « Ma signature » of the window « Signature » (overlay.js), the kept signatures are
 * proposed first, at every opening and after a restart (step 79): the chosen one in the large
 * frame, then one thumbnail each with its name, the last used first; a click or the arrows choose
 * another. « Nouvelle » shows the three tabs instead, with the check box « Garder cette signature
 * pour les prochaines fois ». It is never stored nor ticked by this script: a new signature (made
 * for someone else, say) is kept only when the user ticks it. Nothing is kept before « Valider » of
 * the block on the page: then a ticked signature is kept by /api/signature-gardee
 * (app/routes/signature_gardee.py: the folder of the preferences of the user, nowhere else) with
 * its size on the page, added to those already kept. « Renommer » names the chosen one in place;
 * « Oublier cette signature » deletes its stored files, after a question when the window opened
 * with several (the next one takes its place under the same button).
 *
 * The frame « Ma date manuscrite » (step 96) holds a date written by hand, in the same way as a
 * signature is drawn, and kept apart, one only, with the day it was written. Kept, it is shown at the
 * next opening; another day, the frame says that it is no longer of the day and « Récrire la date »
 * clears it in one click; laying it as it is stays possible. Its check box is ticked beforehand
 * only when a date is kept already: the one rewritten takes its place.
 *
 * « Signer et dater », under « Signature » in the panel, lays a kept signature (the one chosen in
 * the window in this tab since the last one laid or kept, else the last used) and the kept date, in
 * two blocks. Without a signature, without a date or with one of another day, it opens the window
 * and says why: a date that is no longer true is never laid without being seen.
 *
 * Hooks of overlay.js: it calls EditorSignatureGardee.opened(dialog, free) once its window is shown
 * (free: no way of signing was asked for, the kept signature comes first), wanted(dialog) when a
 * signature of that window becomes a block, and validated(block) at « Valider » of a block; this
 * script fills dialog.sig.kept and dialog.sig.date, and lays by EditorSignature.place() and
 * EditorSignature.date(), in EditorSignature.lay(), which applies first what still waits on the page.
 */
(function () {
  "use strict";

  const PATH = "/api/signature-gardee";
  const KEEP = "Garder cette signature pour les prochaines fois";
  const KEEP_DATE = "Garder cette date pour les prochaines fois";
  const FIRST = "premiere";  // the id of a signature alone, which the answer of its keeping leaves out
  let list = [];       // the kept signatures, the last used first
  let chosen = null;   // the id of the one chosen by the user in the window, until one is laid or kept
  let keptDate = null; // the kept date: {day, width, height, image}
  let asked = 0, answered = 0;
  const boxes = new WeakMap();  // the window « Signature » -> its check box
  const datePen = { color: null, width: 3 };

  function api(path, opts = {}) {
    // `own`: these calls never change the document, no input in progress is asked about
    return Editor.api(path, { ...opts, own: true, quiet: true });
  }

  async function refresh() {
    const n = ++asked;
    // nothing kept is shown when it cannot be read
    const [got, dated] = await Promise.all([api(PATH + "/liste").then((a) => a.signatures, () => []),
                                            api(PATH + "/date").then((a) => a.date, () => null)]);
    if (n < answered) return;  // a later call was answered first: its list is newer
    answered = n;
    list = got;
    keptDate = dated;
    syncDated();
  }
  refresh();

  const style = document.createElement("style");
  style.textContent = `
    .sg-big { display: flex; align-items: center; justify-content: center; padding: 14px; box-sizing: border-box;
      box-shadow: inset 0 0 0 2px var(--accent); }
    .sg-big img { max-width: 100%; max-height: 100%; }
    .sg-kept { margin-top: 10px; }
    .sg-row { display: flex; align-items: flex-start; gap: 8px; }
    /* the band: two rows of thumbnails at most, the next ones by scrolling it */
    .sg-band { flex: 1 1 auto; min-width: 0; max-height: 164px; overflow-y: auto; padding: 3px; box-sizing: border-box;
      display: grid; grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); gap: 8px; }
    .sg-row .sg-new { flex: none; margin-top: 3px; }
    .sg-item { min-width: 0; }
    .sg-pick { position: relative; display: block; width: 100%; height: auto; min-height: 0; padding: 4px;
      border-radius: var(--r); background: none; box-shadow: inset 0 0 0 1px var(--line-strong); text-align: center; }
    .sg-pick[aria-checked=true] { box-shadow: inset 0 0 0 2px var(--accent); background: var(--accent-soft); }
    .sg-view { height: 44px; border-radius: 4px; background: var(--sig-pad); padding: 4px; box-sizing: border-box;
      display: flex; align-items: center; justify-content: center; }
    .sg-view img { max-width: 100%; max-height: 100%; }
    .sg-name { display: block; margin-top: 3px; font-size: 12px; line-height: 18px; overflow: hidden;
      text-overflow: ellipsis; white-space: nowrap; }
    .sg-name[hidden] { display: none; }
    .sg-pick[aria-checked=true] .sg-name { font-weight: 600; }
    /* the mark of the chosen one, never the colour alone */
    .sg-pick .ic { display: none; position: absolute; top: 6px; right: 6px; width: 14px; height: 14px; padding: 2px;
      border-radius: 50%; background: var(--accent-fill); color: var(--accent-on); }
    .sg-pick[aria-checked=true] .ic { display: block; }
    .sg-item input { width: 100%; height: 32px; margin-top: 4px; box-sizing: border-box; }
    .sg-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
    .sig-frame .sg-keep { padding-top: 6px; }
    .sg-keep label { color: var(--text); }
    /* every target of the window is 32 px high: the box stays drawn at 16 px, its target grows */
    .sg-keep input[type=checkbox] { height: 32px; }
    .sg-date-pad { outline: 1px dashed var(--line-strong); outline-offset: -1px; box-shadow: none; }
    .sg-date-pad.has-kept canvas, .sg-date-pad.has-kept .hint, .sg-date-pad.has-kept .base { display: none; }
    .sg-date-img { position: absolute; inset: 14px; width: calc(100% - 28px); height: calc(100% - 28px); object-fit: contain; }
    .sg-day { margin: 10px 0 0; font-size: 13px; }
    .sg-day.is-old { color: var(--warn); font-weight: 600; }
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

  // The day of the clock of the PC now, as the store writes it: YYYY-MM-DD.
  function today() {
    const d = new Date();
    const two = (n) => String(n).padStart(2, "0");
    return d.getFullYear() + "-" + two(d.getMonth() + 1) + "-" + two(d.getDate());
  }
  const shownDay = (day) => day.split("-").reverse().join("/");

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

  function size(b) {
    return { width: b.w, height: b.h };
  }

  // Called by overlay.js at « Valider » of the block `b`, before it is written in the PDF.
  async function validated(b) {
    if (b.name === "Date") {
      await dateValidated(b);
      return;
    }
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

  async function dateValidated(b) {
    if (!b.sgKept && !b.sgKeep) return;
    try {
      if (b.sgKept) {
        await api(PATH + "/date/taille", { json: size(b) });
      } else {
        await api(PATH + "/date", { json: { ...size(b), png: b.png, day: b.day } });
        b.sgKept = true;  // a second « Valider », after a refused write of the page, never keeps it twice
        Editor.notify("success", "Date gardée\u00a0: elle vous sera proposée la prochaine fois.");
      }
    } catch (e) {
      if (b.sgKept && e.code === "signature_gardee_none") return;  // forgotten meanwhile: nothing to size
      Editor.notify("warning", "La date n'a pas pu être gardée sur ce PC. Elle est quand même posée sur la page.");
    }
    refresh();
  }

  // The block of the kept signature `s`, in the make() of EditorSignature.lay(); null when it cannot be.
  async function placeKept(s) {
    const b = await keptBlock(s);
    if (b) {
      b.sgKept = s.id;
    } else {
      Editor.notify("error", s.kind === "typed"
        ? "La police de cette signature n'est plus installée sur ce PC\u00a0: signez de nouveau."
        : "La signature gardée n'a pas pu être reprise\u00a0: signez de nouveau.");
    }
    return b;
  }

  // The kept date as EditorSignature.date() lays it.
  function dateToLay() {
    return { png: keptDate.image, width: keptDate.width, day: keptDate.day, kept: true };
  }

  async function keptBlock(s) {
    try {
      if (s.kind === "image") {
        const bytes = Uint8Array.from(atob(s.image.slice(s.image.indexOf(",") + 1)), (ch) => ch.charCodeAt(0));
        const blob = new Blob([bytes], { type: "image/" + s.format });
        const form = new FormData();
        form.append("file", blob, "signature." + (s.format === "jpeg" ? "jpg" : "png"));
        const held = await api("/api/overlay/image-file", { form });
        return await window.EditorSignature.place("image", { held }, s.width);
      } else if (s.kind === "typed") {
        return await window.EditorSignature.place("typed", { text: s.text, font: s.font, color: s.color }, s.width);
      }
      return await window.EditorSignature.place("draw", { png: s.image }, s.width);
    } catch (e) {
      return null;
    }
  }

  // The kept signatures of the window `dialog`: the chosen one in the large frame, one thumbnail
  // each, the last used first, « Nouvelle », and what can be done with the chosen one. `box` is the row
  // of the check box, for a new signature only. Answers {show(list), choosing(on)}.
  function keptSection(dialog, row) {
    const sig = dialog.sig;
    let shown = [];         // the list of this window, its order kept as long as it is open
    let picked = null;
    let several = false;    // at the opening: each is then forgotten after a question
    let renaming = null;    // {commit} while a name is changed in place
    let forgetting = false;
    const big = document.createElement("div");
    big.className = "pad sg-big";
    const large = document.createElement("img");
    large.alt = "Signature choisie";
    large.draggable = false;
    big.appendChild(large);
    const section = document.createElement("div");
    section.className = "sg-kept";
    section.setAttribute("role", "group");
    const band = document.createElement("div");
    band.className = "sg-band";
    band.setAttribute("role", "radiogroup");
    band.setAttribute("aria-label", "Choisir la signature");
    const thumbOf = (s) => band.querySelector('.sg-pick[data-id="' + s.id + '"]');

    // `on`: a kept signature is the one to lay; else a new one, made in the tabs
    function choosing(on) {
      sig.kept = on && picked ? { make: ((s) => () => placeKept(s))(picked) } : null;
      const kept = !!sig.kept;
      sig.tabs.hidden = sig.panel.hidden = row.hidden = kept;
      big.hidden = actions.hidden = !kept;
      for (const p of band.querySelectorAll(".sg-pick")) {
        const chosenOne = kept && p.dataset.id === picked.id;
        p.setAttribute("aria-checked", chosenOne ? "true" : "false");
        p.tabIndex = chosenOne || (!kept && p === band.querySelector(".sg-pick")) ? 0 : -1;
      }
      newButton.classList.toggle("is-on", !kept);
      newButton.setAttribute("aria-pressed", kept ? "false" : "true");
      if (kept) large.src = picked.image;
      else sig.reshow();
      sig.changed();
    }
    // the choice of the user, which « Signer et dater » follows too
    function choose(s) {
      picked = s;
      choosing(true);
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
      section.hidden = !shown.length;
      section.setAttribute("aria-label", shown.length > 1 ? "Signatures gardées" : "Signature gardée");
      band.replaceChildren(...shown.map(thumb));
    }

    // The list read, or read again, shown in the state in place (a new signature begun stays).
    function show(next, first) {
      if (renaming) return;
      shown = next;
      several = shown.length > 1;
      picked = (picked && shown.find((s) => s.id === picked.id)) || current() || null;
      render();
      choosing(shown.length > 0 && (first || !!sig.kept));
      const on = band.querySelector(".sg-pick[aria-checked=true]");
      if (on) on.scrollIntoView({ block: "nearest" });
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
        choosing(true);
        thumbOf(picked).focus();
        return;
      }
      picked = null;
      render();
      choosing(false);
      const tab = dialog.querySelector('[role="tab"][aria-selected="true"]');
      if (tab) tab.focus();
    }

    const newButton = button("Nouvelle", "btn sm sg-new", () => {
      choosing(false);
      const tab = dialog.querySelector('[role="tab"][aria-selected="true"]');
      if (tab) tab.focus();
    });
    newButton.title = "Faire une autre signature\u00a0: image, dessin ou nom tapé";
    newButton.prepend(Editor.icon("plus"));
    const renameButton = button("Renommer", "btn sm", () => { if (renaming) renaming.commit(false); else rename(); });
    // a press on it while a name is typed validates the name, as Entrée: the field keeps the focus
    renameButton.addEventListener("mousedown", (e) => { if (renaming) e.preventDefault(); });
    const forgetButton = button("Oublier cette signature", "btn sm ghost", forget);
    forgetButton.title = "Supprimer cette signature de ce PC";
    const actions = document.createElement("div");
    actions.className = "sg-actions";
    actions.append(renameButton, forgetButton);
    const thumbs = document.createElement("div");
    thumbs.className = "sg-row";
    thumbs.append(band, newButton);
    section.append(thumbs, actions);
    sig.left.append(big, section);
    return { show, choosing };
  }

  function keepRow(text, title) {
    const row = document.createElement("div");
    row.className = "dlg-o sg-keep";
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    label.append(box, text);
    label.title = title;
    row.appendChild(label);
    return { row, box };
  }

  // The frame « Ma date manuscrite » of the window `dialog`. Answers {show()}, the kept date read.
  function dateFrame(dialog) {
    const sig = dialog.sig;
    if (!datePen.color) datePen.color = sig.ink;
    let kept = null;     // the kept date shown, until « Récrire la date »
    let day = null;      // the day of the last stroke
    let ticked = false;  // the box touched by the user: his choice stays
    const pad = sig.inkPad("Cadre de la date", "Écrivez la date à la souris, au stylet ou au doigt.", datePen, () => {
      if (pad.made()) day = today();
      sync();
    });
    pad.element.classList.add("sg-date-pad");
    const img = document.createElement("img");
    img.className = "sg-date-img";
    img.alt = "Date gardée";
    img.draggable = false;
    pad.element.append(img);
    const said = document.createElement("p");
    said.className = "sg-day";
    said.setAttribute("role", "status");
    const again = button("Récrire la date", "btn sm", () => {
      kept = null;
      pad.clear();
      pad.shown();
    });
    again.prepend(Editor.icon("pencil"));
    const forgetButton = button("Oublier la date", "btn sm ghost", forget);
    forgetButton.title = "Supprimer cette date de ce PC";
    const actions = document.createElement("div");
    actions.className = "sg-actions";
    actions.append(again, forgetButton);
    const inks = document.createElement("div");
    inks.className = "dlg-o";
    const ink = document.createElement("span");
    ink.textContent = "Encre";
    inks.append(ink, sig.inkDiscs(datePen, () => pad.restyle(), ["Date en noir", "Date en bleu nuit", "Date en bleu"]));
    const { row, box } = keepRow(KEEP_DATE,
      "La date est gardée sur ce PC, dans le dossier de vos préférences, une fois validée sur la page.");
    box.addEventListener("change", () => { ticked = true; });
    sig.right.append(pad.element, said, inks, row, actions);

    function sync() {
      const old = !!kept && kept.day !== today();
      pad.element.classList.toggle("has-kept", !!kept);
      img.hidden = said.hidden = forgetButton.hidden = !kept;
      inks.hidden = row.hidden = !!kept;
      again.hidden = !kept && !pad.made();
      if (kept) {
        img.src = kept.image;
        said.textContent = old ? "Gardée le " + shownDay(kept.day) + "\u00a0: elle n'est plus du jour."
          : "Écrite et gardée aujourd'hui.";
        said.classList.toggle("is-old", old);
      }
      sig.changed();
    }

    async function forget() {
      try {
        await api(PATH + "/date", { method: "DELETE" });
      } catch (e) {
        Editor.notify("error", "La date gardée n'a pas pu être supprimée. Réessayez.");
        return;
      }
      keptDate = null;
      kept = null;
      if (!ticked) box.checked = false;
      sync();
      pad.shown();
      refresh();
      Editor.notify("success", "Date oubliée\u00a0: ses fichiers sont supprimés de ce PC.");
    }

    function take() {
      if (kept) return dateToLay();
      const drawn = pad.picture();
      if (!drawn) {
        const text = "La date n'est pas écrite\u00a0: écrivez-la dans le cadre « Ma date manuscrite » avant de la poser.";
        sig.tell(text);
        Editor.notify("error", text);
        return null;
      }
      return { png: drawn.png, width: keptDate ? keptDate.width : null, day, kept: false, keep: box.checked };
    }

    sig.date = { made: () => !!kept || pad.made(), take };
    sync();
    pad.shown();
    return { show() {
      if (!pad.made()) kept = keptDate;  // a date begun meanwhile stays
      if (!ticked) box.checked = !!keptDate;
      sync();
    } };
  }

  // Called by overlay.js once its window « Signature » is shown; `free`: opened without a way of signing asked for.
  // Step 57, point 4 (48 B11): read again at every opening, never the copy of the launch: another
  // tab may have forgotten (or kept) a signature since. The copy is shown until then; a signature
  // begun meanwhile in the tabs stays the one to lay.
  async function opened(dialog, free) {
    const { row, box } = keepRow(KEEP,
      "La signature est gardée sur ce PC, dans le dossier de vos préférences, une fois validée sur la page.");
    boxes.set(dialog, box);
    dialog.sig.left.append(row);
    let begun = !free;
    for (const type of ["pointerdown", "input", "click"]) {
      dialog.sig.left.addEventListener(type, () => { begun = true; }, true);
    }
    const section = keptSection(dialog, row);
    const date = dateFrame(dialog);
    const show = () => {
      section.show(list, !begun);
      date.show();
      if (!begun && list.length) dialog.sig.changed().focus();
    };
    show();
    const had = list.length > 0;
    await refresh();
    if (!dialog.isConnected || sigGone(dialog)) return;
    const moved = document.activeElement;
    show();
    // read again, the focus stays where the user put it meanwhile
    if ((begun || had) && moved && moved.isConnected && dialog.contains(moved)) moved.focus();
    dialog.dataset.ready = "true";
  }
  const sigGone = (dialog) => !dialog.open && !dialog.dataset.picking;

  // Called by overlay.js when a new signature of the window `dialog` becomes a block: kept only when
  // the user ticked the box.
  function wanted(dialog) {
    const box = boxes.get(dialog);
    return !!(box && box.checked);
  }

  // The signature of « Signer et dater »: the one chosen in the window, else the last used.
  function current() {
    return list.find((s) => s.id === chosen) || list[0];
  }

  function syncDated() {
    const dated = document.getElementById("sg-sign-and-date");
    if (!dated) return;
    const mine = list.length > 1 ? "Votre signature « " + current().name + " »" : "Votre signature gardée";
    dated.title = mine + " et votre date manuscrite, à placer puis valider";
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
    const say = !list.length
      ? "Aucune signature n'est gardée. Faites votre signature et cochez « " + KEEP + " »\u00a0: « Signer et dater » la posera " +
        "ensuite avec votre date manuscrite."
      : !keptDate ? "Aucune date manuscrite n'est gardée. Écrivez-la dans « Ma date manuscrite » et cochez « " + KEEP_DATE + " »."
        : keptDate.day !== today() ? "Votre date gardée n'est plus du jour\u00a0: récrivez-la, ou posez-la telle quelle." : null;
    if (say) {
      Editor.notify("warning", say);
      const dialog = window.EditorSignature.window(document.getElementById("sg-sign-and-date"));
      if (dialog) dialog.sig.tell(say);
      return;
    }
    const s = current(), date = dateToLay();
    await window.EditorSignature.lay(async () => {
      const signed = await placeKept(s);
      if (signed) await window.EditorSignature.date(date, signed);
      return signed;
    });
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
