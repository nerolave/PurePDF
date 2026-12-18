/* The messages of the capped undo history (step 40).
 *
 * The engine keeps at most HISTORY_CAP bytes of undo history per document (the five last
 * operations always kept) and counts the steps it dropped since the opening in the field
 * undo_dropped of the state of the document (Editor.state.doc). This script reads it at each
 * event "change" of Editor.on and says, by Editor.notify at the level "info":
 *
 *   * FULL, once per document open: the first time undo_dropped is above zero;
 *   * OLDEST, when an undo of the document empties the stack « Annuler » (can_undo going from
 *     true to false, the same document) while steps were dropped.
 *
 * A document without any step dropped shows neither. Every tab of the window has a page, an
 * engine and an instance of this script of its own (step 34): a tab only hides, so a switch of
 * tab neither changes what this page knows nor says anything again. The event "open" (another
 * document shown) starts again for the document now shown. Each message is written after the
 * message of the gesture (setTimeout), so it is the last one read, in the bubble of that gesture
 * when one is shown. No route, no change of core.js.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  if (!Editor) return;

  const FULL = "L'historique d'annulation est plein\u00a0: les opérations les plus anciennes ne " +
    "peuvent plus être annulées.";
  const OLDEST = "Vous êtes revenu à la plus ancienne opération gardée\u00a0: les opérations plus " +
    "anciennes ne peuvent plus être annulées.";

  let told = false;   // FULL already said for the document shown
  let last = null;    // the state of the document at the event before

  function dropped(doc) {
    return doc && Number.isInteger(doc.undo_dropped) ? doc.undo_dropped : 0;
  }

  // The page shows a single bubble (step 11): a message said after a gesture joins the bubble of
  // that gesture, still shown, instead of replacing it (65/B01, 40/B01); the list keeps two lines.
  function say(text) {
    setTimeout(() => {
      const slot = document.getElementById("toast-slot");
      const before = slot && slot.firstElementChild;
      Editor.notify("info", text);
      const now = slot && slot.firstElementChild;
      const words = before && before.querySelector(":scope > span");
      if (!now || !words || now === before) return;
      words.textContent += " " + text;
      slot.replaceChildren(before);
    }, 0);
  }

  Editor.on("change", (state) => {
    const doc = state.doc;
    if (doc && doc !== last && dropped(doc) > 0) {
      if (!told) {
        told = true;
        say(FULL);
      }
      if (last && last.can_undo && !doc.can_undo && doc.can_redo) say(OLDEST);
    }
    last = doc || null;
  });

  Editor.on("open", (state) => {
    told = dropped(state.doc) > 0;  // a document opened has dropped nothing
    last = state.doc || null;
  });
})();
