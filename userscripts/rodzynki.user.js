// ==UserScript==
// @name         Rodzynki: możliwe błędy przewalutowania na Amazon
// @namespace    feed-sync
// @version      0.2.0
// @description  Oznacza na oglądanych stronach Amazon oferty, których cena wygląda na kwotę w EUR wpisaną jako PLN, głębokie rabaty, oferty „2 za 1” i tytuły skopiowane po niemiecku. Działa tylko na stronach otwartych przez użytkownika: nie wysyła zapytań, nie przewija, nie klika, niczego nie zapisuje.
// @match        https://www.amazon.pl/*
// @match        https://www.amazon.de/*
// @grant        none
// @downloadURL  https://raw.githubusercontent.com/miixtom/feed-sync-core/main/userscripts/rodzynki.user.js
// @updateURL    https://raw.githubusercontent.com/miixtom/feed-sync-core/main/userscripts/rodzynki.user.js
// @run-at       document-idle
// ==/UserScript==

/* Zasady (celowo):
 * - Brak fetch/XMLHttpRequest/GM_* — skrypt czyta wyłącznie DOM strony, którą otworzyłeś.
 * - Brak automatycznej nawigacji, przewijania i klikania.
 * - Linki „sprawdź na .de/.pl” otwierasz sam.
 */
(function () {
  "use strict";

  // Kwota w EUR wpisana jako PLN daje cenę ≈ 1/kurs ceny odniesienia.
  // Kurs EUR/PLN 4,0–4,6 i rozrzut ceny odniesienia ±25% (jak w kolektorze).
  const FX_LOW = 1 / (4.6 * 1.25);
  const FX_HIGH = 1 / (4.0 * 0.75);
  const DEEP = 1 / 3; // rabat ≥ 67%

  const MULTI_BUY = /\b2\s*(?:za|w\s+cenie)\s*(?:1|jednego)\b|\bdrugi\w*\s+(?:gratis|za\s+(?:1|grosz))|\b3\s*za\s*2\b|\b2\s*f[üu]r\s*1\b|\b3\s*f[üu]r\s*2\b|\b2\s+zum\s+preis\s+von\s+(?:1|einem)\b|\bzweite[snr]?\s+gratis\b/i;
  const DE_TITLE = /\b(?:damen|herren|kinder|gef[üu]ttert|wasserdicht|f[üu]r|mit|und)\b/i;

  /** "1 234,56 zł", "41,34 €", "1.234,56 €", "1,234.56" → {value, currency} albo null. */
  function parsePrice(text) {
    if (typeof text !== "string") return null;
    const currency = /zł|pln/i.test(text) ? "PLN" : /€|eur/i.test(text) ? "EUR" : null;
    let s = text.replace(/[^\d.,]/g, "");
    if (!/\d/.test(s)) return null;
    const lastComma = s.lastIndexOf(","), lastDot = s.lastIndexOf(".");
    if (lastComma >= 0 && lastDot >= 0) {
      const dec = lastComma > lastDot ? "," : ".";
      const thou = dec === "," ? "." : ",";
      s = s.split(thou).join("").replace(dec, ".");
    } else if (lastComma >= 0) {
      // 1,234,567 (format angielski) → tysiące; w przeciwnym razie przecinek dziesiętny
      s = /^\d{1,3}(,\d{3})+$/.test(s) ? s.split(",").join("") : s.replace(",", ".");
    } else if (lastDot >= 0 && /^\d{1,3}(\.\d{3})+$/.test(s)) {
      s = s.split(".").join(""); // 1.234 = tysiące (DE)
    }
    const value = Number(s);
    return Number.isFinite(value) && value > 0 ? { value, currency } : null;
  }

  /** Ocena jednej oferty. host: "amazon.pl" | "amazon.de". */
  function classify(offer) {
    const flags = [];
    const { price, reference, title, host } = offer;
    const ratio = price && reference && reference.value > 0 ? price.value / reference.value : null;
    const pln = price && (price.currency === "PLN" || (price.currency === null && host === "amazon.pl"));
    if (ratio !== null && pln && ratio >= FX_LOW && ratio <= FX_HIGH) {
      flags.push({ kind: "fx", label: "€→zł? ×" + (1 / ratio).toFixed(2) });
    } else if (ratio !== null && ratio <= DEEP) {
      flags.push({ kind: "deep", label: "−" + Math.round((1 - ratio) * 100) + "%" });
    }
    if (title && MULTI_BUY.test(title)) flags.push({ kind: "multi", label: "2 za 1" });
    if (title && host === "amazon.pl" && DE_TITLE.test(title)) flags.push({ kind: "de", label: "tytuł DE" });
    return flags;
  }

  // Słowa wspólne dla wielu modeli: nie wyznaczają „tego samego modelu”.
  const GENERIC = new Set(("kobiety kobiet damskie damski damska damen herren męskie meskie buty obuwie " +
    "śniegowce sniegowce zimowe zimowy ciepło ciepła ciepłe cieplo ocieplane ocieplany podszewka podszewką " +
    "wyściełany wyscielany gefüttert gefuttert warm wasserdicht winterstiefel schneestiefel stiefel boots " +
    "kolor rozmiar czarny black brown szary beżowy zestaw nowe nowy").split(" "));

  function tokens(title) {
    return (title || "").toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(t => t.length >= 4 && !GENERIC.has(t));
  }

  function median(values) {
    const v = [...values].sort((a, b) => a - b), n = v.length;
    return n % 2 ? v[(n - 1) / 2] : (v[n / 2 - 1] + v[n / 2]) / 2;
  }

  /** Porównanie z podobnymi ofertami na tej samej stronie: ta sama marka (pierwsze słowo)
   *  i co najmniej jedno wspólne słowo modelu. Zwraca listę {index, ratio} odstających w paśmie kursowym.
   *  Wymaga ≥ 2 podobnych ofert z ceną w PLN. */
  function siblingOutliers(offers) {
    const prepared = offers.map(o => {
      const t = (o.title || "").trim().toLowerCase().split(/\s+/)[0] || "";
      const pln = o.price && (o.price.currency === "PLN" || (o.price.currency === null && o.host === "amazon.pl"));
      return { brand: t, words: new Set(tokens(o.title).filter(w => w !== t)), price: pln ? o.price.value : null };
    });
    const out = [];
    prepared.forEach((a, i) => {
      if (a.price === null || !a.brand || !a.words.size) return;
      const peers = prepared.filter((b, j) => j !== i && b.price !== null && b.brand === a.brand &&
        [...a.words].some(w => b.words.has(w))).map(b => b.price);
      if (peers.length < 2) return;
      const ratio = a.price / median(peers);
      if (ratio >= FX_LOW && ratio <= FX_HIGH) out.push({ index: i, ratio });
    });
    return out;
  }

  const api = { parsePrice, classify, siblingOutliers, FX_LOW, FX_HIGH, DEEP };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  // ---------- część przeglądarkowa ----------
  const host = location.hostname.replace(/^www\./, "");
  const other = host === "amazon.pl" ? "amazon.de" : "amazon.pl";
  const COLORS = { fx: "#c62828", deep: "#ef6c00", multi: "#2e7d32", de: "#1565c0" };
  let onlyFlagged = false;

  function text(el) { return el ? (el.textContent || "").trim() : ""; }

  function readCard(card) {
    const priceEl = card.querySelector(".a-price:not(.a-text-price) .a-offscreen");
    const refEl = card.querySelector(".a-price.a-text-price .a-offscreen");
    const titleEl = card.querySelector("h2") || card.querySelector("[data-cy=title-recipe]");
    return { price: parsePrice(text(priceEl)), reference: parsePrice(text(refEl)),
             title: text(titleEl), host, asin: card.getAttribute("data-asin") || "" };
  }

  function badge(flag) {
    const b = document.createElement("span");
    b.textContent = flag.label;
    b.style.cssText = "display:inline-block;margin:2px 4px 2px 0;padding:1px 6px;border-radius:9px;" +
      "font:bold 12px/18px sans-serif;color:#fff;background:" + COLORS[flag.kind];
    return b;
  }

  function mark(card) {
    if (card.dataset.rodzynki) return;
    card.dataset.rodzynki = "1";
    const offer = readCard(card);
    const flags = classify(offer);
    if (!flags.length) { card.dataset.rodzynkiFlag = "0"; return; }
    card.dataset.rodzynkiFlag = flags.some(f => f.kind === "fx") ? "fx" : "1";
    const box = document.createElement("div");
    box.className = "rodzynki-badges";
    box.style.cssText = "margin:4px 0";
    flags.forEach(f => box.appendChild(badge(f)));
    if (/^[A-Z0-9]{10}$/.test(offer.asin)) {
      const a = document.createElement("a");
      a.href = "https://www." + other + "/dp/" + offer.asin;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = "sprawdź na ." + other.split(".")[1];
      a.style.cssText = "font:12px sans-serif;margin-left:4px";
      box.appendChild(a);
    }
    if (card.dataset.rodzynkiFlag === "fx") card.style.outline = "3px solid " + COLORS.fx;
    card.insertBefore(box, card.firstChild);
  }

  function cards() {
    return document.querySelectorAll('div[data-component-type="s-search-result"][data-asin]:not([data-asin=""])');
  }

  function productPage() {
    const titleEl = document.getElementById("productTitle") || document.getElementById("title");
    const core = document.querySelector("#corePriceDisplay_desktop_feature_div, #corePrice_feature_div, #corePrice_mobile_feature_div, #apex_desktop");
    if (!titleEl || !core || core.dataset.rodzynki) return;
    core.dataset.rodzynki = "1";
    const asin = (location.pathname.match(/\/(?:dp|gp\/product)\/([A-Z0-9]{10})/) || [])[1] || "";
    const offer = { price: parsePrice(text(core.querySelector(".a-price:not(.a-text-price) .a-offscreen"))),
                    reference: parsePrice(text(core.querySelector(".a-text-price .a-offscreen, .basisPrice .a-offscreen"))),
                    title: text(titleEl), host, asin };
    const flags = classify(offer);
    const box = document.createElement("div");
    box.className = "rodzynki-badges";
    flags.forEach(f => box.appendChild(badge(f)));
    if (asin) {
      const a = document.createElement("a");
      a.href = "https://www." + other + "/dp/" + asin;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = "ten produkt na ." + other.split(".")[1];
      a.style.cssText = "font:13px sans-serif;margin-left:4px";
      box.appendChild(a);
    }
    core.parentNode.insertBefore(box, core);
  }

  function panel() {
    let p = document.getElementById("rodzynki-panel");
    if (!p) {
      p = document.createElement("div");
      p.id = "rodzynki-panel";
      p.style.cssText = "position:fixed;right:8px;bottom:70px;z-index:99999;background:#222;color:#fff;" +
        "padding:6px 10px;border-radius:12px;font:13px sans-serif;opacity:.9";
      p.addEventListener("click", () => {
        onlyFlagged = !onlyFlagged;
        cards().forEach(c => { c.style.display = onlyFlagged && c.dataset.rodzynkiFlag === "0" ? "none" : ""; });
        update();
      });
      document.body.appendChild(p);
    }
    return p;
  }

  function update() {
    const all = cards();
    let fx = 0, rest = 0;
    all.forEach(c => { if (c.dataset.rodzynkiFlag === "fx") fx++; else if (c.dataset.rodzynkiFlag === "1") rest++; });
    if (!all.length) return;
    panel().textContent = "€→zł: " + fx + " • inne: " + rest + " • " + (onlyFlagged ? "pokaż wszystko" : "tylko oznaczone");
  }

  function siblings() {
    const list = [...cards()];
    const offers = list.map(readCard);
    siblingOutliers(offers).forEach(({ index, ratio }) => {
      const card = list[index];
      if (card.dataset.rodzynkiSibling) return;
      card.dataset.rodzynkiSibling = "1";
      card.dataset.rodzynkiFlag = "fx";
      card.style.outline = "3px solid " + COLORS.fx;
      let box = card.querySelector(".rodzynki-badges");
      if (!box) {
        box = document.createElement("div");
        box.className = "rodzynki-badges";
        box.style.cssText = "margin:4px 0";
        card.insertBefore(box, card.firstChild);
      }
      box.insertBefore(badge({ kind: "fx", label: "€→zł? vs podobne ×" + (1 / ratio).toFixed(1) }), box.firstChild);
    });
  }

  function run() {
    cards().forEach(mark);
    siblings();
    if (onlyFlagged) cards().forEach(c => { if (c.dataset.rodzynkiFlag === "0") c.style.display = "none"; });
    productPage();
    update();
  }

  run();
  let pending = false;
  new MutationObserver(() => {
    if (pending) return;
    pending = true;
    setTimeout(() => { pending = false; run(); }, 400);
  }).observe(document.body, { childList: true, subtree: true });
})();
