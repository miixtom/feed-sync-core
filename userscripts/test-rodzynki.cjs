const test = require("node:test");
const assert = require("node:assert/strict");
const { parsePrice, classify } = require("./rodzynki.user.js");

test("ceny PL, DE i EN", () => {
  for (const [t, v, c] of [["140,00 zł", 140, "PLN"], ["1 234,56 zł", 1234.56, "PLN"], ["1 234,56 zł", 1234.56, "PLN"],
                           ["41,34 €", 41.34, "EUR"], ["1.234,56 €", 1234.56, "EUR"], ["1.234 €", 1234, "EUR"],
                           ["1,234.56", 1234.56, null], ["7,90€", 7.9, "EUR"], ["595 zł", 595, "PLN"]]) {
    assert.deepEqual(parsePrice(t), { value: v, currency: c }, t);
  }
  for (const t of ["", "brak", "0,00 zł", null, undefined, "zł"]) assert.equal(parsePrice(t), null, String(t));
});

const P = (v, c = "PLN") => ({ value: v, currency: c });

test("kwota w EUR wpisana jako PLN na amazon.pl", () => {
  const f = classify({ price: P(140), reference: P(595), title: "Śniegowce damskie", host: "amazon.pl" });
  assert.equal(f[0].kind, "fx");
  assert.match(f[0].label, /×4\.25/);
});

test("pasmo kursowe tylko dla PLN, poza nim głęboki rabat", () => {
  assert.equal(classify({ price: P(140, "EUR"), reference: P(595, "EUR"), title: "x", host: "amazon.de" })[0].kind, "deep");
  assert.equal(classify({ price: P(100), reference: P(1000), title: "x", host: "amazon.pl" })[0].kind, "deep");
  assert.deepEqual(classify({ price: P(80), reference: P(100), title: "x", host: "amazon.pl" }), []);
  assert.deepEqual(classify({ price: P(140), reference: null, title: "x", host: "amazon.pl" }), []);
  // waluta nieznana na amazon.pl traktowana jako PLN
  assert.equal(classify({ price: P(140, null), reference: P(595, null), title: "x", host: "amazon.pl" })[0].kind, "fx");
  // na amazon.de nieznana waluta to nie PLN
  assert.equal(classify({ price: P(140, null), reference: P(595, null), title: "x", host: "amazon.de" })[0].kind, "deep");
});

test("2 za 1 i niemiecki tytuł", () => {
  const kinds = o => classify(o).map(f => f.kind);
  assert.deepEqual(kinds({ price: P(50), reference: null, title: "Powerbank 65W 2 za 1", host: "amazon.pl" }), ["multi"]);
  assert.deepEqual(kinds({ price: P(50), reference: null, title: "Kabel USB 2.0", host: "amazon.pl" }), []);
  assert.deepEqual(kinds({ price: P(50), reference: null, title: "Marka Damen Winterstiefel gefüttert", host: "amazon.pl" }), ["de"]);
  assert.deepEqual(kinds({ price: P(50, "EUR"), reference: null, title: "Marka Damen Winterstiefel gefüttert", host: "amazon.de" }), []);
});

test("skrypt nie wykonuje zapytań sieciowych ani nawigacji", () => {
  const src = require("node:fs").readFileSync(require.resolve("./rodzynki.user.js"), "utf8");
  // Sprawdzamy kod, nie komentarze (komentarze opisują właśnie te zakazy).
  const code = src.replace(/\/\*[\s\S]*?\*\//g, "").split("\n").map(l => l.replace(/(^|[^:"])\/\/.*$/, "$1")).join("\n");
  assert.match(code, /classify/);
  for (const forbidden of [/\bfetch\s*\(/, /XMLHttpRequest/, /GM_/, /location\.(href|assign|replace)\s*=/, /\.click\s*\(/, /scrollTo|scrollBy/, /localStorage|indexedDB|document\.cookie/]) {
    assert.doesNotMatch(code, forbidden, String(forbidden));
  }
  assert.match(src, /@grant\s+none/);
});
