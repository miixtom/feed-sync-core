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
