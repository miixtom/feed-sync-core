import unittest
from unittest.mock import Mock, patch
from collector import resolve
from redirect_strict_probe import trace_strict

BASE = "https://www.pepper.pl"
DIRECT = "https://allegro.pl/oferta/synthetic-widget-123456"
OTHER = "https://allegro.pl/oferta/another-widget-56789"
PORTAL = BASE + "/redirect"

class Tests(unittest.TestCase):
    def check(self, replies, expected, calls):
        fetch = Mock(side_effect=replies)
        self.assertEqual(trace_strict(BASE, "123", set(), fetch), expected)
        self.assertEqual(fetch.call_count, calls)
        for args, kwargs in fetch.call_args_list:
            self.assertTrue(args[0].startswith(BASE + "/"))
            self.assertEqual(kwargs["retries"], 0)

    def test_direct(self):
        self.check([(302, DIRECT, "")], "direct_redirect_product", 1)
    def test_external_hint_only(self):
        self.check([(302, "https://example.org/go?url=" + DIRECT, "")],
                   "unverified_embedded_hint", 1)
    def test_unsafe_hint(self):
        self.check([(302, "http://example.org/go?url=" + DIRECT, "")],
                   "unsafe_destination", 1)
    def test_portal_hint_then_actual_product(self):
        self.check([(302, PORTAL + "?url=" + OTHER, ""), (302, DIRECT, "")],
                   "direct_redirect_product", 2)
    def test_portal_hint_then_no_redirect(self):
        self.check([(302, PORTAL + "?url=" + DIRECT, ""), (200, "", "")],
                   "non_redirect_200", 2)
    def test_conflicting_hint(self):
        self.check([(302, DIRECT + "?url=" + OTHER, "")],
                   "conflicting_product_hint", 1)
    def test_matching_hint(self):
        self.check([(302, DIRECT + "?url=" + DIRECT, "")],
                   "direct_redirect_product", 1)
    def test_legacy_false_positive_counterexamples(self):
        for target in ("https://example.org/go?url=" + DIRECT,
                       "http://example.org/go?url=" + DIRECT):
            with self.subTest(target=target), patch("collector.request", return_value=(302,target,"")):
                self.assertEqual(resolve(BASE,"123")[0],DIRECT)
    def test_denial(self):
        self.check([(403, "", "")], "access_denied", 1)
    def test_unrecognized_shop(self):
        self.check([(302, "https://allegro.pl/kategoria", "")],
                   "known_shop_unrecognized_path", 1)

if __name__ == "__main__":
    unittest.main()
