import unittest
from unittest.mock import patch

import collector as c
from signals import FX_HIGH, FX_LOW, count_signals, format_signals


def deal(**updates):
    item = dict(threadId=1, title="Produkt testowy", price=100, nextBestPrice=400, isExpired=False)
    item.update(updates)
    return item


class Band(unittest.TestCase):
    def test_eur_amount_entered_as_pln(self):
        # 140 EUR listed as 140 PLN; comparison ~ 140 EUR * 4.25 = 595 PLN.
        self.assertEqual(count_signals([deal(price=140, nextBestPrice=595)], "PL")["fx_band"], 1)

    def test_band_edges(self):
        inside = [deal(price=round(FX_LOW * 1000, 4) + 0.01, nextBestPrice=1000),
                  deal(price=round(FX_HIGH * 1000, 4) - 0.01, nextBestPrice=1000)]
        outside = [deal(price=FX_LOW * 1000 - 1, nextBestPrice=1000),
                   deal(price=FX_HIGH * 1000 + 1, nextBestPrice=1000)]
        self.assertEqual(count_signals(inside, "PL")["fx_band"], 2)
        self.assertEqual(count_signals(outside, "PL")["fx_band"], 0)

    def test_only_poland_and_valid_reference(self):
        self.assertEqual(count_signals([deal(price=140, nextBestPrice=595)], "DE")["fx_band"], 0)
        for ref in (None, 0, -5, "brak", float("nan")):
            self.assertEqual(count_signals([deal(price=140, nextBestPrice=ref)], "PL")["fx_band"], 0, ref)

    def test_unusable_items_ignored(self):
        bad = [deal(isExpired=True), deal(_conflicting=True), deal(isLocal=True), deal(title=""),
               deal(price=0), deal(price=None), "nie-słownik", deal(status="expired")]
        result = count_signals(bad, "PL")
        self.assertEqual(result["usable"], 0)
        self.assertEqual(sum(result.values()), 0)


class Words(unittest.TestCase):
    def count(self, title, key, country="PL"):
        return count_signals([deal(title=title)], country)[key]

    def test_currency_words(self):
        for t in ("Błąd cenowy! Buty", "blad walutowy na amazon", "Przewalutowanie EUR->PLN",
                  "Preisfehler Powerbank", "Währungsfehler bei Amazon", "price error"):
            self.assertEqual(self.count(t, "fx_word"), 1, t)
        for t in ("Buty zimowe damskie", "Zwrot błędnie naliczonej opłaty"):
            self.assertEqual(self.count(t, "fx_word"), 0, t)

    def test_multi_buy(self):
        for t in ("Powerbank 65W 2 za 1", "2 w cenie jednego: powerbank", "Drugi gratis!",
                  "3 za 2 na kosmetyki", "2 für 1 Powerbank", "Zweiter gratis", "2 zum Preis von 1"):
            self.assertEqual(self.count(t, "multi_buy"), 1, t)
        for t in ("Kabel USB 2.0", "Ładowarka 2w1", "2 sztuki w zestawie", "Pendrive 32 GB 2 szt.",
                  "Hub 2 x USB 1", "Zestaw 2 za 15 zł", "3 za 25 zł"):
            self.assertEqual(self.count(t, "multi_buy"), 0, t)

    def test_returns(self):
        for t in ("Amazon Warehouse: monitor", "Okazje magazynowe -30%", "B-Ware Kopfhörer",
                  "Ekspres powystawowy", "Zwroty Amazon: laptop"):
            self.assertEqual(self.count(t, "returns"), 1, t)
        self.assertEqual(self.count("Zwrot 20 zł na konto", "returns"), 0)

    def test_german_title_on_polish_portal(self):
        self.assertEqual(self.count("Marka Damen Winterstiefel warm gefüttert", "de_title"), 1)
        self.assertEqual(self.count("Marka Damen Winterstiefel warm gefüttert", "de_title", "DE"), 0)
        self.assertEqual(self.count("Śniegowce damskie Marka", "de_title"), 0)


class Merchant(unittest.TestCase):
    def test_merchant_shapes(self):
        items = [deal(merchant={"merchantName": "Amazon"}), deal(merchantName="amazon.pl"),
                 deal(merchant={"merchantName": "Allegro"}), deal(), deal(merchant={"id": 5})]
        result = count_signals(items, "PL")
        self.assertEqual((result["merchant_field"], result["amazon"]), (3, 2))

    def test_band_and_amazon(self):
        items = [deal(price=140, nextBestPrice=595, merchant={"merchantName": "Amazon"}),
                 deal(price=140, nextBestPrice=595)]
        self.assertEqual(count_signals(items, "PL")["fx_band_amazon"], 1)


class Output(unittest.TestCase):
    def test_no_identifiers_titles_or_prices(self):
        items = [deal(threadId=987654321, title="Tajny tytuł Marka Damen", price=140.55,
                      nextBestPrice=595.17, merchant={"merchantName": "Amazon"})]
        line = format_signals("PL", count_signals(items, "PL"))
        for secret in ("987654321", "Tajny", "140", "595"):
            self.assertNotIn(secret, line)
        self.assertTrue(line.startswith("Signals PL usable=1 "))

    def test_collect_attaches_signals(self):
        import html, json
        body = '<div data-vue3="' + html.escape(json.dumps([deal(threadId=7, price=140, nextBestPrice=595)]),
                                                quote=True) + '"></div>'
        with patch.object(c, "fetch_page", return_value=(200, body)):
            result = c.collect(("PL", "https://www.pepper.pl", "/nowe", "PLN"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["signals"]["fx_band"], 1)

    def test_measurement_never_fails_scan(self):
        import html, json
        body = '<div data-vue3="' + html.escape(json.dumps([deal(threadId=7)]), quote=True) + '"></div>'
        with patch.object(c, "fetch_page", return_value=(200, body)), \
                patch.object(c, "count_signals", side_effect=RuntimeError("bug")):
            result = c.collect(("PL", "https://www.pepper.pl", "/nowe", "PLN"))
        self.assertTrue(result["ok"])
        self.assertIsNone(result["signals"])

    def test_main_without_signals(self):
        import io
        result = dict(country="PL", ok=True, records=1, candidates=[])
        with patch("sys.argv", ["collector", "--scan-only", "--observe-state", "/nonexistent/x"]), \
                patch("sys.stdout", new_callable=io.StringIO) as log, \
                patch.object(c, "collect_safe", return_value=result):
            c.main()
        self.assertNotIn("Signals", log.getvalue())


if __name__ == "__main__":
    unittest.main()
