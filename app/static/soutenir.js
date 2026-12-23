/*
 * soutenir.js: « Soutenir PurePDF » (asked by the human, 2026-12-23), a gift by PayPal, in Bitcoin, or in
 * ETH, USDT and USDC on Ethereum.
 *
 * One quiet button in « À propos », under « Suggérez une amélioration » (event editor:about-top);
 * nothing opens by itself. It opens dialog #don-dialog: « Donner par PayPal » (POST
 * /api/soutenir/ouvrir, app/routes/soutenir.py, opens the browser of the user), then each
 * address with « Copier l'adresse » and its QR code, drawn below once for all: no call leaves the PC.
 *
 * The address and its code go together: tests/e2e/test_fix_soutenir.py pins them and reads
 * the codes shown. An address changed without its code would send a gift elsewhere.
 */
(function () {
  "use strict";

  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  const PAYPAL = "paypal.me/nerolave";   // shown only: the address opened is the one of the server
  // the usual ways to give; a code is 29 modules, correction M
  const COINS = [
    { key: "btc", name: "Bitcoin (BTC)", network: "Sur le réseau Bitcoin seulement", said: "Adresse Bitcoin copiée. Merci\u00a0!",
      address: "bc1qrztdgde6ag4ayffkqzca4m9jqwanlqqlk52vhe", code:
      "M0 0h7v1H0zM12 0h1v1H12zM14 0h1v1H14zM16 0h1v1H16zM19 0h1v1H19zM22 0h7v1H22zM0 1h1v1H0zM6 1h1v1H6zM8 1h1v1H8zM" +
      "10 1h1v1H10zM15 1h1v1H15zM20 1h1v1H20zM22 1h1v1H22zM28 1h1v1H28zM0 2h1v1H0zM2 2h3v1H2zM6 2h1v1H6zM14 2h1v1H14z" +
      "M18 2h3v1H18zM22 2h1v1H22zM24 2h3v1H24zM28 2h1v1H28zM0 3h1v1H0zM2 3h3v1H2zM6 3h1v1H6zM8 3h3v1H8zM12 3h3v1H12zM" +
      "17 3h1v1H17zM22 3h1v1H22zM24 3h3v1H24zM28 3h1v1H28zM0 4h1v1H0zM2 4h3v1H2zM6 4h1v1H6zM9 4h1v1H9zM11 4h1v1H11zM1" +
      "4 4h1v1H14zM16 4h1v1H16zM18 4h3v1H18zM22 4h1v1H22zM24 4h3v1H24zM28 4h1v1H28zM0 5h1v1H0zM6 5h1v1H6zM8 5h2v1H8zM" +
      "12 5h5v1H12zM18 5h1v1H18zM20 5h1v1H20zM22 5h1v1H22zM28 5h1v1H28zM0 6h7v1H0zM8 6h1v1H8zM10 6h1v1H10zM12 6h1v1H1" +
      "2zM14 6h1v1H14zM16 6h1v1H16zM18 6h1v1H18zM20 6h1v1H20zM22 6h7v1H22zM9 7h2v1H9zM12 7h1v1H12zM14 7h2v1H14zM0 8h5" +
      "v1H0zM6 8h4v1H6zM11 8h4v1H11zM16 8h2v1H16zM21 8h1v1H21zM23 8h1v1H23zM25 8h1v1H25zM27 8h1v1H27zM0 9h1v1H0zM4 9h" +
      "1v1H4zM7 9h2v1H7zM10 9h2v1H10zM17 9h1v1H17zM19 9h2v1H19zM22 9h3v1H22zM27 9h2v1H27zM2 10h5v1H2zM10 10h1v1H10zM1" +
      "2 10h1v1H12zM15 10h2v1H15zM18 10h1v1H18zM21 10h1v1H21zM23 10h4v1H23zM0 11h2v1H0zM5 11h1v1H5zM7 11h2v1H7zM11 11" +
      "h1v1H11zM14 11h3v1H14zM19 11h4v1H19zM24 11h2v1H24zM27 11h1v1H27zM1 12h3v1H1zM6 12h5v1H6zM13 12h2v1H13zM17 12h1" +
      "v1H17zM20 12h1v1H20zM23 12h1v1H23zM26 12h1v1H26zM11 13h1v1H11zM13 13h1v1H13zM16 13h1v1H16zM18 13h2v1H18zM22 13" +
      "h5v1H22zM28 13h1v1H28zM2 14h2v1H2zM5 14h3v1H5zM9 14h1v1H9zM12 14h4v1H12zM17 14h1v1H17zM20 14h7v1H20zM1 15h1v1H" +
      "1zM3 15h2v1H3zM7 15h1v1H7zM11 15h2v1H11zM15 15h2v1H15zM18 15h1v1H18zM20 15h3v1H20zM24 15h2v1H24zM2 16h1v1H2zM4" +
      " 16h4v1H4zM10 16h1v1H10zM13 16h5v1H13zM23 16h1v1H23zM26 16h3v1H26zM0 17h4v1H0zM5 17h1v1H5zM8 17h6v1H8zM18 17h3" +
      "v1H18zM22 17h1v1H22zM24 17h1v1H24zM26 17h3v1H26zM0 18h1v1H0zM4 18h1v1H4zM6 18h3v1H6zM10 18h1v1H10zM14 18h4v1H1" +
      "4zM23 18h1v1H23zM25 18h1v1H25zM0 19h1v1H0zM2 19h1v1H2zM5 19h1v1H5zM8 19h3v1H8zM15 19h1v1H15zM18 19h1v1H18zM20 " +
      "19h2v1H20zM24 19h2v1H24zM27 19h2v1H27zM0 20h4v1H0zM5 20h6v1H5zM13 20h3v1H13zM17 20h1v1H17zM20 20h5v1H20zM26 20" +
      "h2v1H26zM8 21h5v1H8zM14 21h1v1H14zM16 21h3v1H16zM20 21h1v1H20zM24 21h5v1H24zM0 22h7v1H0zM8 22h3v1H8zM15 22h6v1" +
      "H15zM22 22h1v1H22zM24 22h1v1H24zM26 22h1v1H26zM0 23h1v1H0zM6 23h1v1H6zM10 23h3v1H10zM14 23h1v1H14zM19 23h2v1H1" +
      "9zM24 23h1v1H24zM27 23h2v1H27zM0 24h1v1H0zM2 24h3v1H2zM6 24h1v1H6zM8 24h1v1H8zM11 24h5v1H11zM17 24h1v1H17zM20 " +
      "24h8v1H20zM0 25h1v1H0zM2 25h3v1H2zM6 25h1v1H6zM8 25h2v1H8zM11 25h1v1H11zM14 25h1v1H14zM16 25h1v1H16zM19 25h2v1" +
      "H19zM26 25h1v1H26zM28 25h1v1H28zM0 26h1v1H0zM2 26h3v1H2zM6 26h1v1H6zM8 26h3v1H8zM12 26h1v1H12zM15 26h1v1H15zM1" +
      "8 26h2v1H18zM21 26h4v1H21zM26 26h2v1H26zM0 27h1v1H0zM6 27h1v1H6zM8 27h2v1H8zM14 27h1v1H14zM20 27h1v1H20zM25 27" +
      "h1v1H25zM27 27h1v1H27zM0 28h7v1H0zM8 28h7v1H8zM16 28h2v1H16zM19 28h1v1H19zM21 28h1v1H21zM24 28h1v1H24zM26 28h1" +
      "v1H26z" },
    { key: "eth", name: "Ethereum (ETH), USDT et USDC", network: "Sur le réseau Ethereum seulement (jetons ERC-20)\u00a0; jamais par Tron, BSC ou un autre réseau",
      said: "Adresse Ethereum copiée. Merci\u00a0!", address: "0xf9ed4C8cCEc9eE3185cb60A2c88e0Fc6d3d6c319", code:
      "M0 0h7v1H0zM10 0h1v1H10zM12 0h1v1H12zM16 0h1v1H16zM19 0h1v1H19zM22 0h7v1H22zM0 1h1v1H0zM6 1h1v1H6zM8 1h1v1H8zM" +
      "10 1h1v1H10zM14 1h4v1H14zM22 1h1v1H22zM28 1h1v1H28zM0 2h1v1H0zM2 2h3v1H2zM6 2h1v1H6zM12 2h1v1H12zM18 2h2v1H18z" +
      "M22 2h1v1H22zM24 2h3v1H24zM28 2h1v1H28zM0 3h1v1H0zM2 3h3v1H2zM6 3h1v1H6zM8 3h3v1H8zM12 3h2v1H12zM15 3h4v1H15zM" +
      "22 3h1v1H22zM24 3h3v1H24zM28 3h1v1H28zM0 4h1v1H0zM2 4h3v1H2zM6 4h1v1H6zM9 4h1v1H9zM14 4h1v1H14zM19 4h2v1H19zM2" +
      "2 4h1v1H22zM24 4h3v1H24zM28 4h1v1H28zM0 5h1v1H0zM6 5h1v1H6zM8 5h2v1H8zM11 5h5v1H11zM18 5h1v1H18zM20 5h1v1H20zM" +
      "22 5h1v1H22zM28 5h1v1H28zM0 6h7v1H0zM8 6h1v1H8zM10 6h1v1H10zM12 6h1v1H12zM14 6h1v1H14zM16 6h1v1H16zM18 6h1v1H1" +
      "8zM20 6h1v1H20zM22 6h7v1H22zM9 7h3v1H9zM15 7h2v1H15zM18 7h2v1H18zM0 8h5v1H0zM6 8h4v1H6zM11 8h1v1H11zM13 8h3v1H" +
      "13zM21 8h1v1H21zM23 8h1v1H23zM25 8h1v1H25zM27 8h1v1H27zM0 9h1v1H0zM2 9h2v1H2zM5 9h1v1H5zM7 9h1v1H7zM10 9h1v1H1" +
      "0zM12 9h1v1H12zM16 9h1v1H16zM18 9h7v1H18zM26 9h1v1H26zM28 9h1v1H28zM0 10h1v1H0zM2 10h1v1H2zM5 10h2v1H5zM10 10h" +
      "1v1H10zM13 10h1v1H13zM15 10h1v1H15zM18 10h1v1H18zM20 10h2v1H20zM23 10h3v1H23zM27 10h1v1H27zM0 11h3v1H0zM5 11h1" +
      "v1H5zM8 11h1v1H8zM12 11h1v1H12zM14 11h1v1H14zM16 11h1v1H16zM20 11h1v1H20zM22 11h4v1H22zM27 11h2v1H27zM0 12h1v1" +
      "H0zM2 12h1v1H2zM4 12h7v1H4zM12 12h2v1H12zM15 12h4v1H15zM20 12h2v1H20zM24 12h1v1H24zM26 12h1v1H26zM3 13h3v1H3zM" +
      "7 13h1v1H7zM14 13h1v1H14zM19 13h1v1H19zM22 13h4v1H22zM27 13h2v1H27zM0 14h1v1H0zM2 14h2v1H2zM6 14h8v1H6zM15 14h" +
      "4v1H15zM21 14h3v1H21zM25 14h1v1H25zM1 15h1v1H1zM3 15h1v1H3zM7 15h2v1H7zM10 15h2v1H10zM14 15h1v1H14zM18 15h1v1H" +
      "18zM24 15h2v1H24zM27 15h1v1H27zM2 16h2v1H2zM6 16h6v1H6zM13 16h1v1H13zM15 16h1v1H15zM17 16h1v1H17zM19 16h2v1H19" +
      "zM24 16h1v1H24zM26 16h3v1H26zM0 17h1v1H0zM5 17h1v1H5zM8 17h2v1H8zM12 17h1v1H12zM14 17h1v1H14zM16 17h1v1H16zM18" +
      " 17h2v1H18zM21 17h5v1H21zM28 17h1v1H28zM0 18h1v1H0zM3 18h2v1H3zM6 18h1v1H6zM8 18h1v1H8zM10 18h1v1H10zM15 18h1v" +
      "1H15zM17 18h2v1H17zM20 18h1v1H20zM23 18h1v1H23zM0 19h1v1H0zM2 19h1v1H2zM5 19h1v1H5zM8 19h3v1H8zM12 19h1v1H12zM" +
      "14 19h1v1H14zM16 19h1v1H16zM24 19h1v1H24zM27 19h1v1H27zM0 20h2v1H0zM3 20h5v1H3zM9 20h2v1H9zM12 20h2v1H12zM15 2" +
      "0h1v1H15zM17 20h2v1H17zM20 20h8v1H20zM8 21h2v1H8zM13 21h5v1H13zM19 21h2v1H19zM24 21h2v1H24zM28 21h1v1H28zM0 22" +
      "h7v1H0zM8 22h1v1H8zM11 22h2v1H11zM15 22h1v1H15zM18 22h3v1H18zM22 22h1v1H22zM24 22h1v1H24zM27 22h1v1H27zM0 23h1" +
      "v1H0zM6 23h1v1H6zM11 23h1v1H11zM14 23h2v1H14zM18 23h1v1H18zM20 23h1v1H20zM24 23h2v1H24zM27 23h2v1H27zM0 24h1v1" +
      "H0zM2 24h3v1H2zM6 24h1v1H6zM8 24h2v1H8zM11 24h1v1H11zM15 24h4v1H15zM20 24h5v1H20zM27 24h2v1H27zM0 25h1v1H0zM2 " +
      "25h3v1H2zM6 25h1v1H6zM8 25h1v1H8zM10 25h1v1H10zM12 25h2v1H12zM17 25h1v1H17zM19 25h2v1H19zM27 25h2v1H27zM0 26h1" +
      "v1H0zM2 26h3v1H2zM6 26h1v1H6zM8 26h1v1H8zM13 26h4v1H13zM18 26h1v1H18zM21 26h1v1H21zM23 26h5v1H23zM0 27h1v1H0zM" +
      "6 27h1v1H6zM8 27h3v1H8zM12 27h2v1H12zM15 27h2v1H15zM18 27h3v1H18zM24 27h1v1H24zM27 27h1v1H27zM0 28h7v1H0zM8 28" +
      "h1v1H8zM10 28h1v1H10zM12 28h1v1H12zM14 28h2v1H14zM17 28h1v1H17zM25 28h2v1H25z" },
  ];

  const style = document.createElement("style");
  style.textContent = `
    #don-open{display:flex;align-items:center;justify-content:center;gap:9px;width:100%;min-height:38px;margin:10px 0 4px}
    #don-open .ic{width:18px;height:18px;flex:none;color:var(--accent-ink)}
    .don-under{display:block;margin:0 0 6px;color:var(--muted);font-size:12px;text-align:center}
    #don-dialog{width:520px;overflow:auto}
    #don-dialog > div{position:relative;padding:22px 24px}
    #don-dialog h2{margin:0 36px 4px 0}
    #don-dialog p{margin:0;color:var(--muted)}
    .don-way{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;margin-top:12px;padding:12px 14px;border-radius:var(--r);
      box-shadow:inset 0 0 0 1px var(--line-strong)}
    .don-way h3{margin:0;font-size:14px}
    .don-way .don-name{flex:1 1 160px}
    .don-way small{color:var(--muted);font-size:12px}
    .don-code{flex:none;width:112px;height:112px;border-radius:4px}
    .don-code rect{fill:white}
    .don-code path{fill:black}
    .don-coin{flex:1 1 200px;min-width:0}
    .don-address{display:block;margin:0 0 10px;font-family:var(--mono,monospace);font-size:12px;user-select:all;overflow-wrap:anywhere}
    #don-said{margin:12px 0 0!important;overflow-wrap:anywhere}
    #don-said:empty{display:none}
    #don-said.is-error{color:var(--danger)}
  `;
  document.head.appendChild(style);

  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  }
  function drawing(markup) {   // markup written in this file only
    const holder = el("span");
    holder.innerHTML = markup;
    return holder.firstChild;
  }

  let dialog = null;
  let opener = null;
  let said;

  function say(message, error = false) {
    said.classList.toggle("is-error", error);
    said.textContent = message;
    if (message) said.scrollIntoView({ block: "nearest" });
  }

  // one gesture at a time, a double click included
  function gesture(button, work, failed) {
    button.addEventListener("click", async (e) => {
      if (e.detail > 1 || dialog.dataset.busy) return;
      dialog.dataset.busy = "1";
      say("");
      try {
        say(await work());
      } catch (error) {
        say(failed, true);
      } finally {
        delete dialog.dataset.busy;
      }
    });
    button.addEventListener("keydown", (e) => { if (e.repeat && e.key !== "Tab") e.preventDefault(); });
    return button;
  }

  function build() {
    const close = el("button", { type: "button", id: "don-close", className: "e83-close", title: "Fermer" },
      drawing('<svg viewBox="0 0 24 24" class="ic" aria-hidden="true" focusable="false"><path d="M5 5l14 14M19 5L5 19"/></svg>'));
    close.setAttribute("aria-label", "Fermer");
    close.addEventListener("click", () => dialog.close());

    const paypal = gesture(el("button", { type: "button", className: "btn primary", id: "don-paypal", textContent: "Donner par PayPal" }),
      async () => {
        const answer = await fetch("/api/soutenir/ouvrir", { method: "POST", headers: { "X-Editor-Token": token } });
        if (!answer.ok) throw new Error("refused");
        return "PayPal s'ouvre dans votre navigateur. Merci\u00a0!";
      }, "Votre navigateur ne s'est pas ouvert. L'adresse est " + PAYPAL + ".");
    const coins = COINS.map((coin) => {
      const copy = gesture(el("button", { type: "button", className: "btn sm", id: "don-copy-" + coin.key, textContent: "Copier l'adresse" }),
        async () => {
          await navigator.clipboard.writeText(coin.address);
          return coin.said;
        }, "L'adresse n'a pas pu être copiée\u00a0: un autre programme occupe peut-être le presse-papiers. Réessayez.");
      const way = el("div", { className: "don-way", id: "don-" + coin.key },
        el("div", { className: "don-name", style: "flex-basis:100%" }, el("h3", { textContent: coin.name }),
          el("small", { textContent: coin.network })),
        drawing('<svg class="don-code" viewBox="-4 -4 37 37" role="img" aria-label="QR code de cette adresse" shape-rendering="crispEdges">'
          + '<rect x="-4" y="-4" width="37" height="37"/><path d="' + coin.code + '"/></svg>'),
        el("div", { className: "don-coin" }, el("span", { className: "don-address", textContent: coin.address }), copy));
      way.setAttribute("role", "group");
      way.setAttribute("aria-label", coin.name);
      return way;
    });

    said = el("p", { id: "don-said" });
    said.setAttribute("role", "status");
    dialog = el("dialog", { id: "don-dialog" }, el("div", {},
      el("h2", { id: "don-title", textContent: "Soutenir PurePDF" }),
      el("p", { textContent: "PurePDF est gratuit et développé par un particulier. Un don l'aide à continuer\u00a0; "
        + "il n'ouvre droit à aucun reçu fiscal et ne change rien au logiciel." }),
      el("div", { className: "don-way" },
        el("div", { className: "don-name" }, el("h3", { textContent: "PayPal" }), el("small", { textContent: PAYPAL })), paypal),
      ...coins,
      said, close));
    dialog.setAttribute("aria-labelledby", "don-title");
    dialog.addEventListener("close", () => { if (opener && opener.isConnected) opener.focus(); });
    document.body.appendChild(dialog);
  }

  document.addEventListener("editor:about-top", (e) => {
    const button = el("button", { type: "button", className: "btn", id: "don-open" },
      drawing('<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 20s-7.500-4.600-7.500-10.200A4.300 4.300 0 0 1 12 7a4.300 4.300 0 0 1 7.500 2.800C19.500 15.400 12 20 12 20z"/></svg>'),
      "Soutenir PurePDF");
    button.setAttribute("aria-haspopup", "dialog");
    button.addEventListener("click", () => {
      if (!dialog) build();
      if (dialog.open) return;
      opener = button;
      say("");
      dialog.showModal();
    });
    e.detail.append(button, el("small", { className: "don-under", textContent: "Un don, si l'envie vous en prend." }));
  });
})();
