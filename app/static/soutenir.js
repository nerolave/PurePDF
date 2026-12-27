/*
 * soutenir.js: « Soutenir PurePDF » (asked by the human, 2026-12-23), a gift by Ko-fi, PayPal or Buy Me a
 * Coffee, in Bitcoin, or in ETH, USDT and USDC on Ethereum.
 *
 * One quiet button in « À propos », under « Suggérez une amélioration » (event editor:about-top);
 * nothing opens by itself. It opens dialog #don-dialog, « Offrez un café à PurePDF » (the visual « Le café
 * offert », chosen by the human on 2026-12-27): one main button, Ko-fi, then a round icon per other way. A page
 * opens in the browser of the user (POST /api/soutenir/ouvrir, app/routes/soutenir.py); a coin unfolds its
 * address, « Copier l'adresse » and its QR code, drawn below once for all: no call leaves the PC.
 *
 * The address and its code go together: tests/e2e/test_fix_soutenir.py pins them and reads
 * the codes shown. An address changed without its code would send a gift elsewhere.
 */
(function () {
  "use strict";

  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  // shown only: the address opened is the one of the server, WAYS. The first one is the main button.
  const PAGES = [
    { way: "kofi", name: "Ko-fi", address: "ko-fi.com/nerolave" },
    { way: "paypal", name: "PayPal", address: "paypal.me/nerolave" },
    { way: "coffee", name: "Buy Me a Coffee", address: "buymeacoffee.com/nerolave" },
  ];
  // drawn here, 32 by 32: no logo is copied
  const ICONS = {
    kofi: '<path fill-rule="evenodd" d="M5 9h18.500a5.200 5.200 0 0 1 0 10.400h-.6A6.500 6.500 0 0 1 16.500 25h-5A6.500 6.500 0 0 1 5 18.500z'
      + 'M23 11.700v5h.5a2.500 2.500 0 0 0 0-5z"/><path class="don-cut" d="M14 21s-5-3-5-6.300a2.700 2.700 0 0 1 5-1.500 2.700 2.700 0 0 1 5 1.500C19 18 14 21 14 21z"/>',
    paypal: '<path opacity=".55" d="M14.500 10h6.300c3.700 0 5.600 2.100 5 5.300-.7 3.500-3.300 5.200-6.800 5.200h-2.500L15.300 27h-4z"/>'
      + '<path d="M10 5h7.300c3.900 0 6 2.100 5.300 5.600-.7 3.700-3.500 5.500-7.200 5.500h-2.900L11.200 23H6.700z"/>',
    coffee: '<path d="M10.500 4h11l1.300 3H25a1 1 0 0 1 1 1v2H6V8a1 1 0 0 1 1-1h2.200zM7.500 11.500h17l-.4 3.500H7.900z'
      + 'M9.400 25l-.3-2.500h13.800l-.3 2.500a3 3 0 0 1-3 2.700h-7.200a3 3 0 0 1-3-2.700z"/><path opacity=".6" d="M8 15.500h16l-.9 6.500H8.900z"/>',
    btc: '<g class="don-line" transform="rotate(10 16 16)"><path d="M12 9h5.500a3.500 3.500 0 0 1 0 7H12zM12 16h6.300a3.500 3.500 0 0 1 0 7H12z'
      + 'M10 9h2M10 23h2M14 6v3M18 6v3M14 23v3M18 23v3"/></g>',
    eth: '<path opacity=".95" d="M16 3v9.700l-8 3.700z"/><path opacity=".6" d="M16 3v9.700l8 3.700z"/><path opacity=".7" d="M16 14.500v6.300l-8-4.400z"/>'
      + '<path opacity=".45" d="M16 14.500v6.300l8-4.400z"/><path opacity=".95" d="M16 22.600V29L8 18z"/><path opacity=".6" d="M16 22.600V29l8-11z"/>',
  };
  const CUP = '<svg class="don-cup" viewBox="0 0 160 130" aria-hidden="true" focusable="false">'
    + '<g class="don-steam"><path d="M58 38c-8-9 8-15 0-27"/><path d="M78 34c-8-9 8-15 0-27"/><path d="M98 38c-8-9 8-15 0-27"/></g>'
    + '<ellipse class="don-shade" cx="78" cy="120" rx="58" ry="7"/>'
    + '<path class="don-mug" fill-rule="evenodd" d="M32 50h92v8h6a18 18 0 0 1 0 38h-9c-5 13-16 22-31 22H66c-20 0-34-15-34-34zM124 67v20h5a10 10 0 0 0 0-20z"/>'
    + '<path class="don-heart" d="M78 104S55 91 55 76a12 12 0 0 1 23-5 12 12 0 0 1 23 5c0 15-23 28-23 28z"/></svg>';
  // the usual ways to give; a code is 29 modules, correction M
  const COINS = [
    { key: "btc", label: "Bitcoin", name: "Bitcoin (BTC)", network: "Sur le réseau Bitcoin seulement", said: "Adresse Bitcoin copiée. Merci\u00a0!",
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
    { key: "eth", label: "Ethereum", name: "Ethereum (ETH), USDT et USDC", network: "Sur le réseau Ethereum seulement (jetons ERC-20)\u00a0; jamais par Tron, BSC ou un autre réseau",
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
    #don-dialog{width:530px;overflow:auto;
      --don-top:#ffe3b8;--don-end:#ffd0a8;--don-title:#3a2010;--don-ink:#6b4427;--don-steam:rgba(150,85,35,.45);
      --don-main:#cf3a35;--don-main-hover:#b9302c}
    .app[data-theme=sombre] #don-dialog{--don-top:#4a2f1c;--don-end:#33221a;--don-title:#fff0df;--don-ink:#e4c5a8;--don-steam:rgba(255,220,185,.45)}
    #don-dialog > div{position:relative;padding:0 26px 22px;text-align:center}
    .don-hero{margin:0 -26px 20px;padding:22px 44px 20px;background:linear-gradient(180deg,var(--don-top),var(--don-end))}
    #don-dialog .don-hero h2{margin:0 0 5px;font-size:23px;color:var(--don-title)}
    #don-dialog .don-hero p{margin:0;text-wrap:balance;color:var(--don-ink)}
    #don-close{color:var(--don-ink)}
    #don-close:hover:not(:disabled){background:var(--don-end);color:var(--don-title)}
    #don-close:focus-visible{outline-color:var(--don-title)}
    .don-cup{display:block;width:140px;margin:0 auto 6px}
    .don-mug{fill:#fff}
    .don-heart{fill:#e5403a}
    .don-shade{fill:rgba(90,45,10,.16)}
    .don-steam{fill:none;stroke:var(--don-steam);stroke-width:5;stroke-linecap:round}
    .don-steam path{animation:don-steam 2.4s ease-in-out 2}
    .don-steam path:nth-child(2){animation-delay:.3s}
    .don-steam path:nth-child(3){animation-delay:.6s}
    @keyframes don-steam{50%{transform:translateY(-6px);opacity:.4}}
    .don-g{display:block;width:26px;height:26px;fill:currentColor}
    .don-line{fill:none;stroke:currentColor;stroke-width:2.8;stroke-linejoin:round;stroke-linecap:round}
    #don-kofi{display:flex;align-items:center;justify-content:center;gap:12px;width:100%;min-height:54px;padding:8px 16px;border:0;border-radius:16px;box-shadow:none;
      background:var(--don-main);color:#fff;font-size:16px;font-weight:600;transition:transform .18s,box-shadow .18s,background .18s}
    #don-kofi .don-cut{fill:var(--don-main)}
    #don-kofi:hover{background:var(--don-main-hover);transform:translateY(-2px);box-shadow:0 10px 24px rgba(207,58,53,.35)}
    #don-dialog .don-or{margin:14px 0 8px;font-size:12.5px;color:var(--muted)}
    .don-dock{display:grid;grid-template-columns:repeat(auto-fit,minmax(86px,1fr));gap:4px;align-items:start}
    .don-dock button{display:block;height:auto;min-height:0;padding:7px 2px;border:0;border-radius:12px;background:none;box-shadow:none;color:var(--text);
      font-size:12px;font-weight:600;line-height:1.25;white-space:normal;text-align:center}
    .don-dock button:hover,.don-dock button[aria-expanded=true]{background:var(--chrome-3)}
    .don-round{display:grid;place-items:center;width:52px;height:52px;margin:0 auto 7px;border-radius:50%;color:#fff;transition:transform .18s}
    .don-dock button:hover .don-round{transform:translateY(-3px) scale(1.05)}
    .don-round.is-paypal{background:linear-gradient(140deg,#0b3f9c,#1478d4)}
    .don-round.is-coffee{background:linear-gradient(140deg,#ffe14a,#ffc21a);color:#34210f}
    .don-round.is-btc{background:linear-gradient(140deg,#f9a53a,#ec7f0c)}
    .don-round.is-eth{background:linear-gradient(140deg,#4b63d8,#7f5be8)}
    .don-way{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin-top:12px;padding:14px;border-radius:14px;text-align:left;
      background:var(--chrome-2);box-shadow:inset 0 0 0 1px var(--line-strong)}
    .don-way[hidden]{display:none}
    .don-way h3{margin:0;font-size:14px}
    .don-way small{display:block;margin:2px 0 8px;color:var(--muted);font-size:12px}
    .don-code{flex:none;width:112px;height:112px;border-radius:4px}
    .don-code rect{fill:white}
    .don-code path{fill:black}
    .don-coin{flex:1 1 200px;min-width:0}
    .don-address{display:block;margin:0 0 10px;font-family:var(--mono,monospace);font-size:12px;user-select:all;overflow-wrap:anywhere}
    #don-dialog .don-note{margin:16px 0 0;font-size:12px;color:var(--muted)}
    @media (prefers-reduced-motion:reduce){.don-steam path{animation:none}#don-kofi,.don-round{transition:none}
      #don-kofi:hover,.don-dock button:hover .don-round{transform:none}}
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
  let unfold;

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

    const icon = (key) => '<svg class="don-g" viewBox="0 0 32 32" aria-hidden="true" focusable="false">' + ICONS[key] + "</svg>";
    const round = (key) => el("span", { className: "don-round is-" + key }, drawing(icon(key)));

    const [main, ...others] = PAGES.map(({ way, name, address }, i) => {
      const button = el("button", { type: "button", id: "don-" + way, title: address });
      if (i) {
        button.append(round(way), name);
        button.setAttribute("aria-label", "Donner par " + name);
      } else {
        button.append(drawing(icon(way)), "Offrir un café avec " + name);
      }
      return gesture(button, async () => {
        const answer = await fetch("/api/soutenir/ouvrir", { method: "POST",
          headers: { "X-Editor-Token": token, "Content-Type": "application/json" }, body: JSON.stringify({ way }) });
        if (!answer.ok) throw new Error("refused");
        return name + " s'ouvre dans votre navigateur. Merci\u00a0!";
      }, "Votre navigateur ne s'est pas ouvert. L'adresse est " + address + ".");
    });

    // one coin unfolded at a time, a second click folds it
    const coins = COINS.map((coin) => {
      const copy = gesture(el("button", { type: "button", className: "btn sm", id: "don-copy-" + coin.key, textContent: "Copier l'adresse" }),
        async () => {
          await navigator.clipboard.writeText(coin.address);
          return coin.said;
        }, "L'adresse n'a pas pu être copiée\u00a0: un autre programme occupe peut-être le presse-papiers. Réessayez.");
      const way = el("div", { className: "don-way", id: "don-" + coin.key, hidden: true },
        drawing('<svg class="don-code" viewBox="-4 -4 37 37" role="img" aria-label="QR code de cette adresse" shape-rendering="crispEdges">'
          + '<rect x="-4" y="-4" width="37" height="37"/><path d="' + coin.code + '"/></svg>'),
        el("div", { className: "don-coin" }, el("h3", { textContent: coin.name }), el("small", { textContent: coin.network }),
          el("span", { className: "don-address", textContent: coin.address }), copy));
      way.setAttribute("role", "group");
      way.setAttribute("aria-label", coin.name);
      const button = el("button", { type: "button", id: "don-show-" + coin.key }, round(coin.key), coin.label);
      button.setAttribute("aria-label", "Donner en " + coin.label);
      button.setAttribute("aria-controls", way.id);
      button.addEventListener("click", (e) => {
        if (e.detail > 1) return;
        say("");
        unfold(way.hidden ? coin.key : null);
        if (!way.hidden) way.scrollIntoView({ block: "nearest" });
      });
      return { key: coin.key, way, button };
    });
    unfold = (key) => coins.forEach((coin) => {
      coin.way.hidden = coin.key !== key;
      coin.button.setAttribute("aria-expanded", String(coin.key === key));
    });
    unfold(null);

    said = el("p", { id: "don-said" });
    said.setAttribute("role", "status");
    dialog = el("dialog", { id: "don-dialog" }, el("div", {},
      el("div", { className: "don-hero" }, drawing(CUP),
        el("h2", { id: "don-title", textContent: "Offrez un café à PurePDF" }),
        el("p", { textContent: "Il est gratuit, sans publicité, et développé par un particulier. Un don l'aide à continuer." })),
      main,
      el("p", { className: "don-or", textContent: "ou par un autre moyen" }),
      el("div", { className: "don-dock" }, ...others, ...coins.map((coin) => coin.button)),
      ...coins.map((coin) => coin.way),
      said,
      el("p", { className: "don-note", textContent: "Un don n'ouvre droit à aucun reçu fiscal et ne change rien au logiciel." }),
      close));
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
      unfold(null);
      dialog.showModal();
    });
    e.detail.append(button, el("small", { className: "don-under", textContent: "Un don, si l'envie vous en prend." }));
  });
})();
