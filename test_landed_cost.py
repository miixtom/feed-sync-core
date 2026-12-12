from decimal import Decimal
import unittest
from landed_cost import shipping_limit, foreign_shipping_limit

class CostTests(unittest.TestCase):
    def test_examples(self):
        self.assertEqual(shipping_limit("88.95", 360), Decimal("91.05"))
        self.assertEqual(shipping_limit("88.95", 360, 70), Decimal("19.05"))
        self.assertEqual(shipping_limit(100, 200), Decimal("0.00"))
        self.assertIsNone(shipping_limit("100.01", 200))
        self.assertEqual(shipping_limit(20, 100, 50, 5), Decimal("25.00"))
    def test_rounding(self):
        self.assertEqual(shipping_limit("0.01", "0.03", 50), Decimal("0.00"))
    def test_foreign(self):
        self.assertEqual(foreign_shipping_limit(20, 400, 4, 50, 0), Decimal("30.00"))
        self.assertEqual(foreign_shipping_limit(20, 400, 4, 50, 2), Decimal("29.01"))
        self.assertIsNone(foreign_shipping_limit(51, 400, 4))
        self.assertEqual(foreign_shipping_limit(20, 400, 4, 50, 0, 40), Decimal("20.00"))
    def test_invalid(self):
        for value in (None, True, "-1", "NaN", "Infinity"):
            with self.assertRaises(ValueError):
                shipping_limit(value, 200)
        for ref, threshold in ((0, 50), (100, 100), (100, -1)):
            with self.assertRaises(ValueError):
                shipping_limit(10, ref, threshold)
        with self.assertRaises(ValueError):
            foreign_shipping_limit(20, 400, 0)

if __name__ == "__main__":
    unittest.main()
