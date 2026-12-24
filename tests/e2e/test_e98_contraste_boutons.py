"""Step 98, recette point 1: the text of every button holds 4.5:1 on its ground, in both themes, for each
of the eight accents and each background (72 looks), at rest, under the pointer, and pressed.

Every button the page holds is measured, shown or not (a hidden element keeps its computed colours): the
page of the start, a document with each task opened, and the windows « Options », « Partager »,
« Imprimer », « Signature » and « Donner mon avis ». The pointer is played by a copy of the rules
« :hover » bound to a class. A disabled button is left out, as WCAG 1.4.3 does: its pale text says that
it does nothing."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e56_contraste as c56
import test_e56_options_page as opt

TASKS = ["Pages", "Ajouter", "Annoter", "Corriger", "Formulaire", "Structure", "Convertir"]
MINIMUM = 4.5

PREPARE = r"""() => {
  // each copy right after its rule: at equal weight, the order decides
  for (const sheet of document.styleSheets)
    for (let i = sheet.cssRules.length - 1; i >= 0; i--) {
      const rule = sheet.cssRules[i];
      if (rule.selectorText && rule.selectorText.includes(':hover'))
        sheet.insertRule(rule.selectorText.replaceAll(':hover', '.e98-over') + '{' + rule.style.cssText + '}', i + 1);
    }
  const style = document.createElement('style');
  style.textContent = '*{transition:none!important;animation:none!important}';
  document.head.appendChild(style);

  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1;
  const ctx = canvas.getContext('2d', {willReadFrequently: true});
  const seen = new Map();
  const rgba = (value) => {
    if (seen.has(value)) return seen.get(value);
    const m = value.match(/^rgba?\(([^)]+)\)$/);
    const s = value.match(/^color\(srgb ([^)]+)\)$/);
    let out;
    if (m) { const n = m[1].split(/[ ,/]+/).map(Number); out = [n[0], n[1], n[2], n.length > 3 ? n[3] : 1]; }
    else if (s) { const n = s[1].split(/[ /]+/).map(Number); out = [n[0]*255, n[1]*255, n[2]*255, n.length > 3 ? n[3] : 1]; }
    else { ctx.clearRect(0, 0, 1, 1); ctx.fillStyle = value; ctx.fillRect(0, 0, 1, 1);
           const d = ctx.getImageData(0, 0, 1, 1).data; out = [d[0], d[1], d[2], d[3] / 255]; }
    seen.set(value, out);
    return out;
  };
  const over = (f, b) => [0, 1, 2].map((i) => f[i] * f[3] + b[i] * (1 - f[3])).concat(1);
  const lum = (c) => { const [r, g, b] = c.map((v) => v / 255).map((v) => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
                       return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const ground = (node) => {
    const layers = [];
    for (let e = node; e; e = e.parentElement) {
      const c = rgba(getComputedStyle(e).backgroundColor);
      if (c[3] > 0) layers.push(c);
      if (c[3] === 1) break;
    }
    return layers.reverse().reduce((b, f) => over(f, b), rgba(getComputedStyle(document.documentElement).backgroundColor));
  };
  const name = (b) => (b.id ? '#' + b.id : '.' + String(b.className)) + ' « ' +
    (b.getAttribute('aria-label') || b.textContent.trim()).slice(0, 40) + ' »';
  // the smallest ratio among the texts of the button, [ratio, text colour, ground]
  const worst = (b) => {
    let low = null;
    const walk = document.createTreeWalker(b, NodeFilter.SHOW_TEXT);
    while (walk.nextNode()) {
      const holder = walk.currentNode.parentElement;
      if (!walk.currentNode.data.trim() || holder.closest('svg,.sr-only')) continue;
      const style = getComputedStyle(holder);
      if (parseFloat(style.fontSize) === 0) continue;   // the name of an icon, not drawn
      const bg = ground(holder), r = ratio(over(rgba(style.color), bg), bg);
      if (!low || r < low[0]) low = [r, style.color, bg.map(Math.round).join(',')];
    }
    return low;
  };
  window.e98measure = (minimum) => {
    const gaps = [];
    let count = 0;
    const say = (b, state) => {
      const low = worst(b);
      if (!low) return;
      count += 1;
      if (low[0] < minimum) gaps.push(name(b) + ' ' + state + ' ' + low[0].toFixed(2) + ':1 ' + low[1] + ' on ' + low[2]);
    };
    for (const b of document.querySelectorAll('button,[role=button],[role=tab],[role=menuitem]')) {
      if (b.disabled || b.getAttribute('aria-disabled') === 'true') continue;
      say(b, 'at rest');
      b.classList.add('e98-over');
      say(b, 'under the pointer');
      b.classList.remove('e98-over');
      for (const attr of ['aria-pressed', 'aria-selected']) {
        const was = b.getAttribute(attr);
        if (was === null || was === 'true') continue;
        b.setAttribute(attr, 'true');
        say(b, attr);
        b.setAttribute(attr, was);
      }
    }
    return {count, gaps};
  };
}"""


def _pdf():
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page()
    doc[0].insert_text((72, 100), "Facture du mois")
    return doc.tobytes()


def _gaps(page, where, combinations=None):
    page.evaluate(PREPARE)
    gaps, counts = {}, set()
    for theme, accent, fond in combinations or c56.COMBINATIONS:
        opt.set_theme(page, theme)
        c56.set_combination(page, theme, accent, fond)
        got = page.evaluate("(m) => window.e98measure(m)", MINIMUM)
        counts.add(got["count"])
        for g in got["gaps"]:
            gaps.setdefault(g.split(" »")[0], f"{where} {theme}/{accent}/{fond}: {g}")
    assert min(counts) > 10, f"{where}: {counts} texts of buttons measured"
    return list(gaps.values())


def _document(page, ui):
    opt.look_read(page)
    ui.open_bytes(page, "facture.pdf", _pdf())
    ui.wait_open(page, "facture.pdf", 2)


def test_the_buttons_of_the_start_page(page):
    opt.look_read(page)
    gaps = _gaps(page, "accueil")
    assert not gaps, "\n".join(gaps)


def test_the_buttons_of_every_task(page, ui):
    _document(page, ui)
    for task in TASKS:   # the commands of a task are built when it opens
        ui.open_task(page, task)
    gaps = _gaps(page, "document")
    assert not gaps, "\n".join(gaps)


@pytest.mark.parametrize("opener, box", [("#btn-options", "#options-dialog"), ("#btn-share", "[role=dialog]"),
                                         ("#btn-print", "dialog[open]"), ("#e80-rail", "#e80-dialog")])
def test_the_buttons_of_a_window(page, ui, opener, box):
    _document(page, ui)
    page.locator(opener).click()
    expect(page.locator(box).first).to_be_visible()
    gaps = _gaps(page, opener)
    assert not gaps, "\n".join(gaps)


def test_the_buttons_of_the_signature_window(page, ui):
    _document(page, ui)
    ui.signature_tab(page, "Dessiner")
    gaps = _gaps(page, "Signature")
    assert not gaps, "\n".join(gaps)


def test_the_ground_of_a_main_button_stays_near_its_accent(page):
    """The user chose the accents: a ground may move away from its accent in lightness, by a tenth at most."""
    import colorsys

    opt.look_read(page)
    for theme in ("sombre", "clair"):
        opt.set_theme(page, theme)
        for accent, _ in opt.ACCENTS:
            opt.put_look(page, accent=accent)
            c = opt.colours(page, ["--accent", "--accent-fill"])
            one, two = (colorsys.rgb_to_hls(*(v / 255 for v in c56._rgba(c[n])[0])) for n in ("--accent", "--accent-fill"))
            turn = abs(one[0] - two[0])
            assert min(turn, 1 - turn) < 0.01 and abs(one[1] - two[1]) <= 0.1, (theme, accent, c)
