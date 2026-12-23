/*
 * remarque.js: « Suggérez une amélioration » (step 80, « Envoyer une remarque » until 2026-12-23).
 * Two ways in: the wide button of « À propos » and « Suggérer », always in the bar of the tasks.
 *
 * A button at the head of the view « À propos » (event editor:about-top of apropos.js, after the
 * box of the update) opens dialog #e80-dialog: the kind, a title, a description, the technical
 * facts that go with the remark (shown as they will be written, each one can be left out), then
 * « Par mail », « Sur GitHub » and « Copier ».
 *
 * Nothing is sent from here: POST /api/remarque/ouvrir (app/routes/remarque.py) opens the mail
 * program or the browser of the user on the remark written, and the user sends it there. The page
 * names « mail » or « github », never an address, and reads nothing of the document. The remark
 * stays in the window once closed, until PurePDF closes: it is written on no disk.
 *
 * The calls go out by fetch, never by Editor.api: none changes the document (as recents.js).
 */
(function () {
  "use strict";

  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  const KINDS = [["bug", "Problème"], ["idee", "Idée"], ["autre", "Autre"]];
  const PLACES = { mail: "votre messagerie", github: "GitHub" };

  const style = document.createElement("style");
  style.textContent = `
    #e80-open{display:flex;align-items:center;justify-content:center;gap:9px;width:100%;min-height:42px;margin:12px 0 4px;font-size:14px}
    /* white letters on the accent of the dark theme are too pale: the light accent, dark letters */
    [data-theme=sombre] #e80-open:enabled{background:var(--accent-ink);border-color:var(--accent-ink);color:var(--chrome)}
    #e80-open .ic{width:20px;height:20px;flex:none}
    .e80-under{display:block;margin:0 0 6px;color:var(--muted);font-size:12px;text-align:center}
    .rail #e80-rail{color:var(--accent-ink);background:var(--accent-soft);margin-bottom:4px}
    #e80-to{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;margin-top:14px;padding:9px 12px;border-radius:var(--r);
      background:var(--accent-soft);color:var(--accent-ink);box-shadow:inset 0 0 0 1px var(--accent)}
    #e80-to .ic{width:18px;height:18px;flex:none}
    #e80-address{font-size:15px;font-weight:600;user-select:all;overflow-wrap:anywhere}
    #e80-to .btn{margin-left:auto}
    #e80-dialog{width:560px;overflow:auto}
    #e80-dialog > div{position:relative;padding:22px 24px}
    #e80-dialog h2{margin:0 36px 4px 0}
    #e80-dialog .e80-muted{color:var(--muted);font-size:12px;margin:0}
    #e80-kind{display:inline-flex;margin:16px 0 0;padding:0;border:0;border-radius:var(--r);overflow:hidden;
      background:var(--chrome-2);box-shadow:inset 0 0 0 1px var(--line-strong)}
    #e80-kind label{position:relative;margin:0;padding:7px 16px;cursor:pointer;border-radius:var(--r)}
    #e80-kind input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
    #e80-kind label:has(input:checked){background:var(--accent-soft);color:var(--accent-ink);font-weight:600;
      box-shadow:inset 0 0 0 1px var(--accent)}
    #e80-kind label:has(input:focus-visible){outline:2px solid var(--accent);outline-offset:-3px}
    #e80-dialog .e80-label{margin:14px 0 5px}
    #e80-dialog input[type=text]{width:100%}
    #e80-dialog textarea{resize:vertical;min-height:86px}
    #e80-dialog .e80-check{display:flex;align-items:flex-start;gap:9px;margin:0}
    #e80-dialog .e80-check input{flex:none;margin-top:1px}
    #e80-join{display:flex;align-items:flex-start;gap:12px;margin:16px 0 8px}
    #e80-join .e80-check{flex:1}
    #e80-choose{flex:none;height:auto;min-height:0;padding:0;background:none;box-shadow:none;color:var(--accent-ink);
      text-decoration:underline;font-size:12.5px}
    #e80-facts{display:grid;gap:7px;margin:0 0 10px 25px}
    #e80-facts[hidden]{display:none}
    #e80-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
    #e80-said{margin:12px 0 0;overflow-wrap:anywhere}
    #e80-said:empty{display:none}
    #e80-said.is-error{color:var(--danger)}
  `;
  document.head.appendChild(style);

  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  }

  // drawn here: the set of symbols of the page is closed
  const MAIL = '<rect x="3.500" y="5.500" width="17" height="13" rx="2"/><path d="M4 7l8 6 8-6"/>';
  function icon(drawn) {
    const holder = el("span");
    holder.innerHTML = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + drawn + "</svg>";
    return holder.firstChild;
  }

  async function call(path, json) {
    const init = { headers: { "X-Editor-Token": token } };
    if (json) {
      init.method = "POST";
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(json);
    }
    const response = await fetch("/api/remarque" + path, init);
    const data = await response.json().catch(() => null);
    if (!response.ok) throw Object.assign(new Error("refused"), { code: data && data.error, over: data && data.over });
    return data;
  }

  let opening = false;
  let dialog = null;      // built once: the remark typed survives a closing
  let mail = "";
  let facts = [];         // [{key, text}], in the order they are written
  let kept = new Set();
  let title, text, said, all, allText, choose, list, buttons;
  let opener = null;

  let shownScale = 100;   // the one the window shows, hence the one written

  // the scale of the screen of this window
  const scale = () => Math.min(1000, Math.max(10, Math.round((window.devicePixelRatio || 1) * 100)));
  const textOf = (fact) => (fact.key === "echelle" ? "affichage " + shownScale + "\u00a0%" : fact.text);

  function say(message, error = false) {
    said.classList.toggle("is-error", error);
    said.textContent = message;
    if (message) said.scrollIntoView({ block: "nearest" });   // a low window scrolls
  }

  function drawFacts() {
    shownScale = scale();
    const shown = kept.size ? facts.filter((f) => kept.has(f.key)) : facts;
    all.checked = kept.size > 0;
    allText.textContent = "Joindre " + shown.map(textOf).join(", ");
    list.replaceChildren(...facts.map((fact) => {
      const input = el("input", { type: "checkbox", checked: kept.has(fact.key) });
      input.dataset.key = fact.key;
      input.addEventListener("change", () => {
        if (input.checked) kept.add(fact.key); else kept.delete(fact.key);
        drawFacts();
        list.querySelector('[data-key="' + fact.key + '"]').focus();
      });
      const words = textOf(fact);
      return el("label", { className: "e80-check" }, input, el("span", {}, words[0].toUpperCase() + words.slice(1)));
    }));
  }

  function refusal(e, to) {
    const copy = "utilisez « Copier », puis collez-le dans un mail à " + mail + ".";
    if (e.code === "remarque_empty") { title.focus(); return "Donnez un titre à votre message."; }
    if (e.code === "remarque_title_too_long") { title.focus(); return "Ce titre est trop long\u00a0: 200 caractères au plus."; }
    if (e.code === "remarque_too_long") {
      const less = e.over > 0 ? " d'environ " + e.over.toLocaleString("fr-FR") + (e.over > 1 ? " caractères" : " caractère") : "";
      if (!to) return "Votre message est trop long pour être copié. Raccourcissez-le" + less + ".";
      return "Votre message est trop long pour s'ouvrir dans " + PLACES[to] + ". Raccourcissez-le" + less + ", ou " + copy;
    }
    if (e.code === "clipboard") return "Le message n'a pas pu être copié\u00a0: un autre programme occupe peut-être le presse-papiers. Réessayez.";
    if (e.code === "remarque_open_failed" && to === "mail") return "Aucune messagerie ne s'est ouverte sur ce PC. Pour envoyer votre message, " + copy;
    if (e.code === "remarque_open_failed") return "Votre navigateur ne s'est pas ouvert. Pour envoyer votre message, " + copy;
    return "Le message n'a pas pu être préparé. Réessayez.";
  }

  function remark() {
    return { genre: dialog.querySelector("input[name=e80-kind]:checked").value, titre: title.value, texte: text.value,
             infos: facts.map((f) => f.key).filter((key) => kept.has(key)), echelle: shownScale };
  }

  // one gesture at a time: a double click must not open two tickets
  async function run(to, work) {
    if (dialog.dataset.busy) return;
    dialog.dataset.busy = "1";
    buttons.forEach((b) => b.setAttribute("aria-disabled", "true"));
    say("");
    try {
      say(await work());
    } catch (e) {
      say(refusal(e, to), true);
    } finally {
      delete dialog.dataset.busy;
      buttons.forEach((b) => b.removeAttribute("aria-disabled"));
    }
  }

  function send(to) {
    return run(to, async () => {
      await call("/ouvrir", { ...remark(), vers: to });
      return to === "mail"
        ? "Votre messagerie s'ouvre sur un mail déjà écrit\u00a0: relisez-le, puis envoyez-le. Si rien ne s'ouvre, utilisez « Copier », puis écrivez à " + mail + "."
        : "GitHub s'ouvre dans votre navigateur sur un ticket déjà rempli\u00a0: relisez-le, puis validez-le.";
    });
  }

  function copy() {
    return run(null, async () => {
      const reply = await call("/texte", remark());
      try {
        await navigator.clipboard.writeText(reply.text);
      } catch (e) {
        throw Object.assign(new Error("clipboard"), { code: "clipboard" });
      }
      return "Message copié. Collez-le dans un mail à " + mail + ".";
    });
  }

  function build() {
    const heading = el("h2", { id: "e80-title", textContent: "Suggérez une amélioration" });
    const close = el("button", { type: "button", id: "e80-close", className: "e83-close", title: "Fermer" });
    close.setAttribute("aria-label", "Fermer");
    close.innerHTML = '<svg viewBox="0 0 24 24" class="ic" aria-hidden="true" focusable="false"><path d="M5 5l14 14M19 5L5 19"/></svg>';
    close.addEventListener("click", () => dialog.close());

    const kind = el("div", { id: "e80-kind" });
    kind.setAttribute("role", "radiogroup");
    kind.setAttribute("aria-label", "Genre du message");
    KINDS.forEach(([value, name], i) => kind.append(
      el("label", {}, el("input", { type: "radio", name: "e80-kind", value, checked: i === 0 }), name)));

    title = el("input", { type: "text", id: "e80-name", autocomplete: "off" });
    text = el("textarea", { id: "e80-text", rows: 4 });
    all = el("input", { type: "checkbox", id: "e80-all" });
    all.addEventListener("change", () => { kept = new Set(all.checked ? facts.map((f) => f.key) : []); drawFacts(); });
    allText = el("span");
    choose = el("button", { type: "button", id: "e80-choose", textContent: "Choisir" });
    choose.setAttribute("aria-label", "Choisir les informations jointes");
    choose.setAttribute("aria-expanded", "false");
    choose.setAttribute("aria-controls", "e80-facts");
    choose.addEventListener("click", () => {
      list.hidden = !list.hidden;
      choose.setAttribute("aria-expanded", list.hidden ? "false" : "true");
    });
    list = el("div", { id: "e80-facts", hidden: true });
    list.setAttribute("role", "group");
    list.setAttribute("aria-label", "Informations jointes");

    const byMail = el("button", { type: "button", className: "btn primary", id: "e80-mail", textContent: "Par mail" });
    const onGitHub = el("button", { type: "button", className: "btn", id: "e80-github", textContent: "Sur GitHub" });
    const copied = el("button", { type: "button", className: "btn", id: "e80-copy", textContent: "Copier" });
    onGitHub.setAttribute("aria-describedby", "e80-note");
    byMail.addEventListener("click", () => send("mail"));
    onGitHub.addEventListener("click", () => send("github"));
    copied.addEventListener("click", copy);
    // a double click, or Entrée held down, is one gesture, even once the first press was answered
    const actions = el("div", { id: "e80-actions" }, byMail, onGitHub, copied);
    actions.addEventListener("click", (e) => { if (e.detail > 1) e.stopPropagation(); }, true);
    actions.addEventListener("keydown", (e) => { if (e.repeat && e.key !== "Tab") e.preventDefault(); });
    buttons = [byMail, onGitHub, copied];

    said = el("p", { id: "e80-said" });
    said.setAttribute("role", "status");

    const address = el("span", { id: "e80-address", textContent: mail });
    const copyAddress = el("button", { type: "button", className: "btn sm", id: "e80-copy-address", textContent: "Copier l'adresse" });
    copyAddress.addEventListener("click", () => run(null, async () => {
      try {
        await navigator.clipboard.writeText(mail);
      } catch (e) {
        throw Object.assign(new Error("clipboard"), { code: "clipboard" });
      }
      return "Adresse copiée\u00a0: " + mail + ".";
    }));
    buttons.push(copyAddress);
    const to = el("div", { id: "e80-to" }, icon(MAIL), el("span", { textContent: "Destinataire" }), address, copyAddress);

    dialog = el("dialog", { id: "e80-dialog" }, el("div", {},
      heading, el("p", { className: "e80-muted", textContent: "Un problème, une idée, une question." }), kind,
      el("label", { className: "e80-label", htmlFor: "e80-name", textContent: "Titre" }), title,
      el("label", { className: "e80-label", htmlFor: "e80-text", textContent: "Description" }), text,
      el("div", { id: "e80-join" }, el("label", { className: "e80-check" }, all, allText), choose), list,
      el("p", { className: "e80-muted", id: "e80-note", textContent: "PurePDF n'y ajoute jamais le nom ni le contenu de vos documents. "
        + "Sur GitHub, le message est public et demande un compte." }),
      to, actions, said, close));
    dialog.setAttribute("aria-labelledby", "e80-title");
    dialog.addEventListener("close", () => { if (opener && opener.isConnected) opener.focus(); });
    document.body.appendChild(dialog);
    // the window moved to another screen, or the scale of Windows changed
    window.addEventListener("resize", () => { if (dialog.open && scale() !== shownScale) drawFacts(); });
  }

  async function open(from) {
    if (opening || (dialog && dialog.open)) return;
    opening = true;
    try {
      if (!facts.length) {
        const got = await call("");
        mail = got.mail;
        facts = [...got.infos, { key: "echelle" }];
        kept = new Set(facts.map((f) => f.key));
      }
    } catch (e) {
      Editor.notify("error", "La fenêtre des suggestions n'a pas pu s'ouvrir. Réessayez.");
      return;
    } finally {
      opening = false;
    }
    if (!dialog) build();
    opener = from;
    say("");
    drawFacts();
    dialog.showModal();
    title.focus();
  }

  document.addEventListener("editor:about-top", (e) => {
    const button = el("button", { type: "button", className: "btn primary", id: "e80-open" }, Editor.icon("bulb"), "Suggérez une amélioration");
    button.setAttribute("aria-haspopup", "dialog");
    button.addEventListener("click", () => open(button));
    e.detail.append(button, el("small", { className: "e80-under", textContent: "Un problème, une idée, une question." }));
  });

  // always in sight: above « À propos », in the bar of the tasks
  const about = document.getElementById("btn-about");
  if (about) {
    const rail = el("button", { type: "button", id: "e80-rail", title: "Suggérez une amélioration" }, Editor.icon("bulb"), el("span", { textContent: "Suggérer" }));
    rail.setAttribute("aria-label", "Suggérez une amélioration");
    rail.setAttribute("aria-haspopup", "dialog");
    rail.addEventListener("click", () => open(rail));
    about.before(rail);
  }
})();
