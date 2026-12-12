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
