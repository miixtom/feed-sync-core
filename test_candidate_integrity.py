import unittest
from collector import shipping_cost, select

class CandidateIntegrity(unittest.TestCase):
    def test_conflicting_free_shipping(self):
        self.assertIsNone(shipping_cost({"shipping":{"isFree":True,"price":12}}))
        self.assertIsNone(shipping_cost({"shipping":{"isFree":True,"price":"unknown"}}))
        self.assertEqual(shipping_cost({"shipping":{"isFree":True,"price":0}}),0)
        self.assertEqual(shipping_cost({"shipping":{"isFree":True}}),0)

    def test_price_error_requires_positive_price(self):
        for price in (None, 0, -1, "unknown"):
            items = {"123":{"title":"Błąd cenowy", "isExpired":False,
                            "price":price,"nextBestPrice":100}}
            candidates, stats = select(items,"PL")
            self.assertEqual(candidates,[])
            self.assertEqual(stats["missing"],1)

    def test_priced_error_remains_candidate(self):
        items = {"123":{"title":"Błąd cenowy", "isExpired":False,
                        "price":1,"nextBestPrice":100}}
        self.assertEqual(len(select(items,"PL")[0]),1)

    def test_conflicting_status_never_becomes_an_observation(self):
        base = dict(title="Produkt", isExpired=False, price=10, nextBestPrice=100)
        items = {str(i): dict(base, status=status) for i, status in enumerate(
            ("deleted", "deactivated", "pending", "disabled"))}
        items["4"] = dict(base, status="activated")
        items["5"] = dict(base, status="activated", isExpired=1)
        observations = []
        selected, stats = select(items, "PL", observations)
        self.assertEqual([x["id"] for x in selected], ["4"])
        self.assertEqual([x["id"] for x in observations], ["4"])
        self.assertEqual(stats["unknown"], 5)

    def test_two_scans_only_export_authenticated_run_identifier(self):
        import os
        import tempfile
        from io import StringIO
        from pathlib import Path
        from unittest.mock import patch
        import collector
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "state.json"
            output = Path(folder) / "out"
            result = dict(country="PL", ok=True, records=1,
                          candidates=[dict(id="private-id", price=123.45)])
            with patch.dict(os.environ, OBSERVATION_SECRET="test-only-secret-key",
                            RESTORED_KEY="observations-v1-42-1", GITHUB_OUTPUT=str(output)), \
                 patch("sys.argv", ["collector", "--scan-only", "--observe-state", str(state)]), \
                 patch("sys.stdout", new_callable=StringIO) as log, \
                 patch.object(collector, "collect_safe", return_value=result), \
                 patch.object(collector, "send") as send:
                self.assertEqual(collector.main(), 0)
                self.assertFalse(output.exists())
                self.assertEqual(collector.main(), 0)
                self.assertEqual(output.read_text(), "restored=42-1\n")
                os.environ["RESTORED_KEY"] += "\nextra=value"
                self.assertEqual(collector.main(), 0)
                self.assertEqual(output.read_text(), "restored=42-1\n")
                send.assert_not_called()
                for value in ("private-id", "123.45", "test-only-secret-key"):
                    self.assertNotIn(value, state.read_text() + log.getvalue())

    def test_variant_evidence(self):
        import json
        from collector import shop_evidence
        offer = dict(price=100, priceCurrency="PLN", availability="InStock",
                     **{"@type": "Offer"})
        product = {"@type": "Product", "asin": "B000000001", "offers": offer}
        def signal(data):
            body = '<script type="application/ld+json">' + json.dumps(data) + '</script>'
            return shop_evidence(body, 100, "PLN", "B000000001")
        self.assertEqual(signal(product), "asin_price_stock_signal")
        self.assertEqual(signal(dict(product, asin="B000000002")), "variant_mismatch")
        self.assertEqual(signal(dict(product, asin=None)), "variant_unconfirmed")
        self.assertEqual(signal(dict(product, offers=[offer, dict(offer, priceCurrency="EUR")])),
                         "ambiguous")
        self.assertEqual(signal([product, {"@type": "Product"}]), "ambiguous")
        self.assertEqual(signal(dict(product, offers=dict(offer, price=0))), "no_structured_offer")

    def test_source_coverage(self):
        from unittest.mock import patch
        import collector
        for items, expected in (({}, "no_records"), ({"1": {"price": None}}, "no_usable_records"),
                                ({"1": dict(title="Test", price=99, nextBestPrice=100,
                                            isExpired=False)}, None)):
            with patch.object(collector, "fetch_page", return_value=(200, "")), \
                 patch.object(collector, "extract_items", return_value=items):
                result = collector.collect(collector.SOURCES[0])
                self.assertEqual(result.get("reason"), expected)
                self.assertEqual(result["ok"], expected is None)
                self.assertFalse(result.get("candidates"))

    def test_duplicate_conflicts_are_order_independent(self):
        import json
        from collector import extract_items
        base = dict(threadId=123, price=10, nextBestPrice=100, isExpired=False, title="Test")
        for change in (dict(isExpired=True), dict(price=30), dict(status="deleted"),
                       dict(nextBestPrice=40), dict(isLocal=True)):
            other = dict(base, **change)
            for pair in ([base, other], [other, base]):
                items = extract_items("<script>" + json.dumps(pair) + "</script>")
                candidates, stats = select(items, "PL")
                self.assertEqual(candidates, [])
                self.assertEqual(stats["conflicting"], 1)
        same = dict(base, price="10.00", status="activated")
        items = extract_items("<script>" + json.dumps([base, same]) + "</script>")
        self.assertEqual(len(select(items, "PL")[0]), 1)

    def test_publication_age_and_coverage(self):
        from collector import publication_summary
        now = 1700000900
        dated = dict(publishedAt=1700000000000, datePublished="2023-11-14T22:13:20Z")
        unknown = [dict(updatedAt=now), dict(publishedAt=now+1), dict(publishedAt=True),
                   dict(datePublished="2023-11-14T22:13:20"), dict(publishedAt="invalid"),
                   dict(dated, publishedAt=now), dict(dated, _conflicting=True)]
        self.assertEqual(publication_summary(unknown, now), "unknown")
        self.assertEqual(publication_summary(unknown + [dated], now), "within15m dated 1/8")
        self.assertEqual(publication_summary([dated], now+1), "within1h dated 1/1")
        self.assertEqual(publication_summary([dated], now+2701), "over1h dated 1/1")

    def test_smoke_exports_only_aggregate_publication_data(self):
        import collector
        import os
        import tempfile
        from io import StringIO
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "output"
            item = dict(title="private", isExpired=False, price=10, nextBestPrice=100,
                        publishedAt=1700000000)
            with patch.dict(os.environ, GITHUB_OUTPUT=str(output)), \
                 patch("sys.argv", ["collector", "--scan-only"]), \
                 patch("sys.stdout", new_callable=StringIO) as log, \
                 patch("collector.time.time", return_value=1700000300), \
                 patch.object(collector, "fetch_page", return_value=(200, "")), \
                 patch.object(collector, "extract_items", return_value={"1": item}):
                self.assertEqual(collector.main(), 0)
                self.assertEqual(output.read_text(),
                                 "publication=PL within15m dated 1/1 priced 1 candidates 1 | "
                                 "DE within15m dated 1/1 priced 1 candidates 1\n")
                self.assertNotIn("private", log.getvalue())

    def test_book_filter_preserves_hardware(self):
        for title in ("Notebook", "Chromebook", "E-Book-Reader", "Czytnik e-booków",
                      "Czytnik ebook", "Ebook reader"):
            item = dict(title=title, isExpired=False, price=10, nextBestPrice=100)
            self.assertEqual(len(select({"1": item}, "PL")[0]), 1, title)
        for title in ("Ebook", "E-book", "Zestaw e-booków", "3 E-Books"):
            item = dict(title=title, isExpired=False, price=10, nextBestPrice=100)
            self.assertEqual(select({"1": item}, "PL")[1]["digital"], 1, title)
