import html
import json
import unittest
from unittest.mock import patch
import collector as c

def deal(**updates):
    item = dict(threadId=123, title="Produkt testowy", price=100, nextBestPrice=400,
                isExpired=False, shipping={"price": 30})
    item.update(updates)
    return item

class CollectorTests(unittest.TestCase):
    def test_extract_and_dedup(self):
        payload = html.escape(json.dumps([deal(), deal()]), quote=True)
        result = c.extract_items('<div data-vue3="' + payload + '"></div>')
        self.assertEqual(list(result), ["123"])

    def test_shipping_and_threshold(self):
        selected, _ = c.select({"1": deal(price=100, nextBestPrice=200,
                                           shipping={"price": 30})}, "PL")
        self.assertFalse(selected)
        selected, _ = c.select({"1": deal()}, "PL")
        self.assertAlmostEqual(selected[0]["net"], 67.5)
        self.assertEqual(selected[0]["estimated"], 130)

    def test_german_shipping_not_assumed(self):
        selected, _ = c.select({"1": deal(shipping={"isFree": True})}, "DE")
        self.assertIsNone(selected[0]["estimated"])
        self.assertIsNone(selected[0]["net"])

    def test_unknown_shipping_and_status(self):
        items = {"1": deal(shipping={"price": 0}),
                 "2": deal(isExpired=None),
                 "3": deal(isExpired=True),
                 "4": deal(isLocal=True)}
        selected, stats = c.select(items, "PL")
        self.assertEqual([x["id"] for x in selected], ["1"])
        self.assertIsNone(selected[0]["shipping"])
        self.assertEqual((stats["unknown"], stats["expired"], stats["local"]), (1, 1, 1))

    def test_exceptional_savings_and_error(self):
        items = {"1": deal(price=1000, nextBestPrice=1600, shipping={"isFree": True}),
                 "2": deal(price=None, nextBestPrice=None, title="Błąd cenowy")}
        selected, _ = c.select(items, "PL")
        self.assertEqual([x["id"] for x in selected], ["1"])
        # Unpriced price-error claims are not actionable candidates.

    def test_physical_apple_tv(self):
        selected, _ = c.select({"1": deal(title="Apple TV 4K urządzenie")}, "PL")
        self.assertEqual(len(selected), 1)

    def test_direct_product(self):
        self.assertEqual(c.direct_product("https://www.amazon.pl/Name/dp/B00FXK2QXG?tag=tracking"),
                         "https://www.amazon.pl/dp/B00FXK2QXG")
        self.assertIsNone(c.direct_product("https://amazon.pl.example.com/dp/B00FXK2QXG"))
        self.assertIsNone(c.direct_product("https://allegro.pl/affiliate"))
        self.assertIsNone(c.direct_product("https://foo@www.amazon.pl/dp/B00FXK2QXG"))
        self.assertEqual(c.direct_product("https://www.ibood.com/pl/s-pl/o/name/11473896"),
                         "https://www.ibood.com/pl/s-pl/o/name/11473896")

    def test_resolve_without_visiting_affiliate(self):
        redirect = "https://path.pepper.pl/redirect?url=https%3A%2F%2Fwww.amazon.pl%2Fdp%2FB00FXK2QXG"
        with patch.object(c, "request", return_value=(302, redirect, "")) as request:
            url, _ = c.resolve("https://www.pepper.pl", "123")
            self.assertEqual(url, "https://www.amazon.pl/dp/B00FXK2QXG")
            request.assert_called_once()

    def test_redirect_scope(self):
        with patch.object(c, "request", return_value=(302, "https://example.com/", "")) as request:
            self.assertEqual(c.fetch_page("https://www.pepper.pl/nowe", c.PORTALS), (0, ""))
            request.assert_called_once()

    def test_shop_evidence_not_full_verification(self):
        offer = {"@type": "Offer", "price": 100, "priceCurrency": "PLN",
                 "availability": "https://schema.org/InStock"}
        product = {"@type": "Product", "offers": offer}
        body = '<script type="application/ld+json">' + json.dumps(product) + '</script>'
        self.assertEqual(c.shop_evidence(body, 100, "PLN"), "price_stock_signal")
        self.assertEqual(c.shop_evidence(body, 90, "PLN"), "price_mismatch")
        self.assertEqual(c.shop_evidence("Robot Check", 100, "PLN"), "blocked")
        product["offers"] = [offer, offer]
        body = '<script type="application/ld+json">' + json.dumps(product) + '</script>'
        self.assertEqual(c.shop_evidence(body, 100, "PLN"), "ambiguous")

    def test_no_retry_after_block(self):
        denied = set()
        url = "https://www.amazon.pl/dp/B00FXK2QXG"
        with patch.object(c, "fetch_page", return_value=(403, "")) as fetch:
            self.assertEqual(c.shop_check(url, 100, "PLN", denied), "HTTP 403")
            self.assertEqual(c.shop_check(url, 100, "PLN", denied), "blocked_this_run")
            fetch.assert_called_once()

    def test_report_does_not_claim_verified(self):
        report = c.report([{"country": "PL", "ok": False, "reason": "HTTP 403"}])
        self.assertIn("Zweryfikowane okazje: 0", report)
        self.assertIn("BLAD ZRODLA", report)

    def test_delivery_budget_report(self):
        for country, currency, base in (("PL", "PLN", "https://www.pepper.pl"),
                                        ("DE", "EUR", "https://www.mydealz.de")):
            selected, stats = c.select({"1": deal(price=100, nextBestPrice=400)}, country)
            result = dict(country=country, currency=currency, base=base, ok=True,
                          records=1, candidates=selected, stats=stats)
            with patch.object(c, "resolve", return_value=(None, "unresolved")):
                report = c.report([result])
            self.assertIn("Limit doplat do 50% rabatu wg ceny portalu: 100.00 " + currency, report)
            self.assertIn("Zweryfikowane okazje: 0", report)
            if country == "DE":
                self.assertIn("Dostawa do PL: NIEPOTWIERDZONA", report)
                self.assertIn("nie uwzglednia polskiej ceny rynkowej", report)


    def test_observe_candidates_keeps_sources_separate(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            memory = c.Memory(Path(d) / "state.json", b"test-key-only-1234567", day=100)
            results = [dict(country="PL", ok=True, candidates=[dict(id="1", price=100)]),
                       dict(country="DE", ok=True, candidates=[dict(id="1", price=100)]),
                       dict(country="ERR", ok=False)]
            self.assertEqual(c.observe_candidates(results, memory)["new"], 2)
            self.assertEqual(c.observe_candidates(results, memory)["unchanged"], 2)
            results[0]["candidates"][0]["price"] = 75
            self.assertEqual(c.observe_candidates(results, memory)["lower_band"], 1)

    def test_observe_below_threshold_without_promoting_to_candidate(self):
        observations = []
        items = {"1": deal(price=100, nextBestPrice=110),
                 "2": deal(isExpired=True),
                 "3": deal(price=0, nextBestPrice=0)}
        selected, _ = c.select(items, "PL", observations)
        self.assertFalse(selected)
        self.assertEqual(observations, [dict(id="1", price=100)])
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            memory = c.Memory(Path(d) / "state.json", b"test-key-only-1234567", day=100)
            result = dict(country="PL", ok=True, candidates=[], observations=observations)
            self.assertEqual(c.observe_candidates([result], memory)["new"], 1)
            observations[0]["price"] = 75
            self.assertEqual(c.observe_candidates([result], memory)["lower_band"], 1)
            self.assertFalse(result["candidates"])

if __name__ == "__main__":
    unittest.main()
