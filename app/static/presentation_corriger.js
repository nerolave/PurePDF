/*
 * presentation_corriger.js: « Corriger » (T) in the mode « Modifier » of « Présentation » (the user, 2026-12-27).
 *
 * A click on a paragraph opens it on the page: the zone of richtext.js (window.RichTextZone), the one of
 * « Modifier le paragraphe », whose panel stays out of sight under the presentation. The tool chosen in
 * the editor has no part in it, and comes back as it was.
 *
 *   Written: Ctrl+Entrée, Tab, a press anywhere else, a button of the bar, the end of the presentation.
 *   A paragraph left as it was is only closed. Échap gives the text up, then « Modifier », then the
 *   presentation. A text refused stays open with its reason, which stays in sight until the next change;
 *   the button pressed meanwhile does nothing.
 *   Each correction is a step of the presentation (Editor.presentation.through): Ctrl+Z takes it back;
 *   it is kept at the end without a question.
 *   With no text open the pages are dragged, zoomed and turned as in « Présenter »; Alt and an arrow
 *   choose a word (presentation.js), Entrée opens its paragraph. Letters run no command: typed after a
 *   click they go to the text once it opens, with nothing open they say to click first.
 *   A scanned page is corrected in the editor, a text added by the tool « Texte » with « Remplir »: said,
 *   not opened.
 *
 * presentation.js catches every event of the mode: owns() and ownsKey() tell it those of the text,
 * key() the keys of this file, click() a click on a page.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const viewer = document.getElementById("viewer");
  if (!Editor || !Editor.presentation || !viewer) return;
  const stand = Editor.presentation;

  const HELLO = "Corriger\u00a0: cliquez sur un paragraphe. Ctrl+Entrée pour valider, Échap pour annuler";
  const MISSED = "Cliquez sur un paragraphe, un titre ou un élément de liste";
  const FIRST = "Cliquez d'abord sur le paragraphe à corriger. Échap pour terminer";
  const FORBIDDEN = "Les restrictions de ce PDF interdisent de corriger son texte";
  const WRITTEN = "Paragraphe corrigé (Ctrl+Z pour revenir en arrière)";
  const HELD = "Une saisie est en cours dans l'éditeur sur une autre page\u00a0: terminez-la d'abord";

  let on = false;
  let allowed = null;    // whether the file lets its text be changed: a promise, asked by start()
  let opening = null;    // the click whose paragraph is being read: {text: what is typed meanwhile}
  let sending = null;    // the promise of the text being written
  let told = null;       // what the editor says of that write: [{kind, text}]
  let refused = false;   // the reason of the text refused is in sight
  let left = false;      // the press going on closed a text: its click says nothing of an empty place

  const zones = () => window.RichTextZone;
  const text = () => (zones() ? zones().zone() : null);
  const typing = () => !!text() && document.activeElement === text().el;

  function start() {
    on = true;
    allowed = Editor.api("/api/remplir/droits", { quiet: true }).then((r) => r.page, () => true);
    allowed.then((ok) => { if (!ok && on) stand.say(FORBIDDEN); });
    // the mark Ctrl+Z goes back to is taken before a paragraph opens: a call made under it would be asked about
    stand.through(async () => {}, false);
    stand.say(HELLO);
  }

  // The tool is left, or the presentation: a text still open is written; refused then, it stays open in
  // the editor, whose panel shows it.
  function stop() {
    opening = null;
    settle();
    on = false;
  }

  function hush() {
    if (refused) stand.hush();
    refused = false;
  }

  function drop() {
    hush();
    if (text()) zones().drop();
  }

  // ---- a click on a page --------------------------------------------------------------------------

  function click(spot) {
    if (!on || !spot || !Editor.state.doc) return;
    const mine = opening = { text: "" }, quiet = left;
    const here = () => on && opening === mine && stand.active();
    open(spot, here, quiet).then(() => {
      if (here() && typing() && mine.text) document.execCommand("insertText", false, mine.text);
    }).catch(console.error).finally(() => { if (opening === mine) opening = null; });
  }

  async function open(spot, here, quiet) {
    if (!await allowed) { if (here()) stand.say(FORBIDDEN); return; }
    await stand.idle();   // the text just left is written first
    if (sending) await sending;
    if (!here() || text() || !Editor.state.doc) return;
    // the zone lies on the current page
    if (Editor.state.page !== spot.page) {
      if (Editor.inputPending()) { stand.say(HELD); return; }
      Editor.showAt(spot.page, viewer.scrollTop, null);
    }
    const [a, b, c, d, e, f] = Editor.state.doc.pages[spot.page].derotation;
    const point = { page: spot.page, x: a * spot.x + c * spot.y + e, y: b * spot.x + d * spot.y + f };
    await zones().openAt(point, () => here() && Editor.state.page === spot.page,
      () => { if (!quiet) stand.say(MISSED); });
  }

  // ---- the text is written ------------------------------------------------------------------------

  // Resolves to true when no text is left open; refused, it stays open, its reason told.
  function settle() {
    if (sending) return sending;
    const z = text();
    if (!z) return Promise.resolve(true);
    hush();
    if (typing()) z.el.blur();
    z.el.contentEditable = "false";
    told = [];
    sending = stand.through(async () => { await zones().settle(); }, false).then(() => {
      const said = told;
      sending = told = null;
      if (text() !== z) {
        const warnings = said.filter((s) => s.kind === "warning").map((s) => s.text);
        if (said.length && stand.active()) {
          stand.say(warnings.length ? warnings.join(" ") : WRITTEN);
          stand.awake(true);   // the bar, which carries the message, went while the text was typed
        }
        return true;
      }
      z.el.contentEditable = "true";
      if (!on || !stand.active()) return false;
      z.el.focus({ preventScroll: true });
      if (z.saved) zones().selectPositions(z.saved);
      z.el.scrollIntoView({ block: "nearest", inline: "nearest" });
      const why = said.filter((s) => s.kind === "error").map((s) => s.text).join(" ");
      refused = true;
      stand.say((why || "Non écrit\u00a0: réessayez.") + " Échap pour laisser le texte d'origine.", true);
      return false;
    });
    return sending;
  }

  // the reason goes with the next change of the text
  for (const type of ["beforeinput", "paste"]) viewer.addEventListener(type, hush, true);

  // what the editor says is behind the presentation
  const notify = Editor.notify;
  Editor.notify = function (kind, message) {
    if (typeof message === "string") {
      if (told) told.push({ kind, text: message });
      else if (on && stand.active()) stand.say(message);
    }
    return notify.apply(this, arguments);
  };

  // saving and closing write the text first
  if (Editor.holdTexts) Editor.holdTexts({ ask: () => (on ? settle() : Promise.resolve(true)), pending: () => on && !!text() });

  // ---- what presentation.js asks ------------------------------------------------------------------

  const WRITES = /^([abcghiuvxyz]|enter|backspace|delete|home|end|arrow.*|control|shift)$/i;

  // the keys the text takes itself, those of its formatting too; e.key is missing for a paste or a cut
  function ownsKey(e) {
    if (!on || !typing()) return false;
    if (!e.key || e.isComposing || e.keyCode === 229) return true;
    if (/^(Escape|Tab|F\d+)$/.test(e.key) || (e.key === "Enter" && e.ctrlKey)) return false;
    if (e.altKey && !e.ctrlKey) return false;
    return (e.ctrlKey && !e.altKey) || e.metaKey ? WRITES.test(e.key) : true;
  }

  // the keys of this file; true: taken
  function key(e) {
    if (!on) return false;
    const plain = e.ctrlKey === e.altKey && !e.metaKey;   // AltGr is both
    if (e.key === "Escape" && (text() || opening)) {
      opening = null;
      if (!sending) drop();
      return true;
    }
    if (typing()) {
      if (e.key === "Tab" && plain) { settle(); return false; }   // on to the bar
      if (e.key === "Enter" && e.ctrlKey) settle();
      return true;   // a command key while typing (Ctrl+S, F5) runs nothing of the presentation
    }
    if (opening && e.key !== "Tab" && plain) {
      if (e.key === "Backspace") opening.text = opening.text.slice(0, -1);
      else if (e.key.length === 1) opening.text += e.key;
      return true;
    }
    const free = !document.activeElement || document.activeElement === document.body;
    if (!free || !plain || !/^\p{L}$/u.test(e.key)) return false;
    if (!sending) stand.say(FIRST);
    return true;
  }

  // the gestures left to the text
  function owns(e) {
    if (!on || !text() || sending || !text().el.contains(e.target)) return false;
    return !/^(drag|drop|contextmenu)/.test(e.type);
  }

  // a press out of the text writes it
  function press() {
    if (!on) return;
    opening = null;
    left = !!text();
    settle();
  }

  stand.corrector = { start, stop, settle, press, click, owns, ownsKey, key, open: () => !!text(), held: () => refused,
    place: () => { if (text()) zones().placeZone(); } };
})();
