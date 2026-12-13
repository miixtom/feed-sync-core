import unittest
from unittest.mock import Mock
from redirect_pair_probe import compare_pair

BASE = "https://www.pepper.pl"
DIRECT = "https://allegro.pl/oferta/synthetic-widget-123456"
OTHER = "https://allegro.pl/oferta/another-widget-56789"
PORTAL = BASE + "/redirect"

class Tests(unittest.TestCase):
    def check(self, replies, expected, calls, denied=None):
        fetch = Mock(side_effect=replies)
        result = compare_pair(BASE, "123", set() if denied is None else denied, fetch)
        self.assertEqual(result, expected)
        self.assertEqual(fetch.call_count, calls)
        for args, kwargs in fetch.call_args_list:
            self.assertTrue(args[0].startswith(BASE + "/"))
            self.assertEqual(kwargs["retries"], 0)

    def test_direct(self):
        self.check([(302, DIRECT, "")], ("recognized", "direct_redirect_product"), 1)
    def test_external_hint(self):
        self.check([(302, "https://example.org/go?url=" + DIRECT, "")],
                   ("recognized", "unverified_embedded_hint"), 1)
    def test_unsafe_hint(self):
        self.check([(302, "http://example.org/go?url=" + DIRECT, "")],
                   ("recognized", "unsafe_destination"), 1)
    def test_conflict(self):
        self.check([(302, DIRECT + "?url=" + OTHER, "")],
                   ("recognized", "conflicting_product_hint"), 1)
    def test_portal_hint_then_no_redirect(self):
        self.check([(302, PORTAL + "?url=" + DIRECT, ""), (200, "", "")],
                   ("recognized", "non_redirect_200"), 2)
    def test_portal_chain(self):
        self.check([(302, PORTAL, ""), (302, DIRECT, "")],
                   ("recognized", "direct_redirect_product"), 2)
    def test_incomplete(self):
        self.check([TimeoutError()], ("incomplete_replay", "request_error"), 1)
    def test_denial(self):
        denied = set()
        self.check([(429, "", "")], ("unresolved", "access_denied"), 1, denied)
        self.check([], ("incomplete_replay", "blocked_this_run"), 0, denied)
    def test_unknown_shop(self):
        self.check([(302, "https://example.org/product", "")],
                   ("unresolved", "other_external_destination"), 1)

if __name__ == "__main__":
    unittest.main()
