// Step 64 (B27): the top bar gives up its room to the name of the document by need, not at fixed
// widths. Each level of data-room on the bar (app.css) frees more room: 1 hides the count of the
// pages (also shown over the thumbnails), 2 the decoration, 3 the labels of the buttons;
// « Rechercher » narrows at 2 and 3 (step 86). The bar takes the lowest level at which the name is
// read whole, the highest when none is enough; the
// fixed widths of app.css (1280, 1024, 960 px) stay floors, applied before any script runs. Rule:
// a wider window never gives the name less room than a narrower one (with fixed widths, the name
// lost two thirds of its room one pixel above 959 px).
(() => {
  "use strict";
  const bar = document.getElementById("toolbar");
  const name = document.getElementById("doc-name");
  if (!bar || !name) return;
  const LEVELS = 3;

  function fit() {
    let room = 0;
    for (;;) {
      bar.dataset.room = String(room);
      if (room === LEVELS || name.scrollWidth <= name.clientWidth) return;
      room++;
    }
  }

  window.addEventListener("resize", fit);
  // the name, the mark « modifié », a button shown or hidden: the room needed changes; the field
  // « Rechercher » and its panel keep their room whatever they show (step 86)
  const find = document.getElementById("find-box");
  const changed = (records) => { if (!find || records.some((r) => !find.contains(r.target))) fit(); };
  new MutationObserver(changed).observe(bar, { subtree: true, childList: true, characterData: true,
    attributes: true, attributeFilter: ["hidden"] });
  if (document.fonts) document.fonts.ready.then(fit);
  fit();
})();
