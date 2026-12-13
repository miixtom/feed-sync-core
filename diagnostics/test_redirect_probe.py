import unittest
from unittest.mock import Mock
from redirect_probe import trace

BASE = "https://www.pepper.pl"
DIRECT = "https://allegro.pl/oferta/synthetic-widget-123456"
OTHER = "https://example.org/item"
PORTAL = "https://www.pepper.pl/redirect"

class Tests(unittest.TestCase):
    def check(self, replies, expected, denied=None, calls=None):
        fetch = Mock(side_effect=replies)
        self.assertEqual(trace(BASE, "123", set() if denied is None else denied, fetch), expected)
        if calls is not None:
            self.assertEqual(fetch.call_count, calls)
        for args, kwargs in fetch.call_args_list:
            self.assertTrue(args[0].startswith(BASE + "/"))
            self.assertEqual(kwargs["retries"], 0)

    def test_direct(self):
        self.check([(302, DIRECT, "")], "recognized_product_link", calls=1)
    def test_unknown_shop(self):
        self.check([(302, OTHER, "")], "other_external_destination", calls=1)
    def test_known_shop_path(self):
        self.check([(302, "https://allegro.pl/kategoria", "")], "known_shop_unrecognized_path", calls=1)
    def test_no_follow_unsafe(self):
        self.check([(302, "http://example.org/item", "")], "unsafe_destination", calls=1)
    def test_portal_chain(self):
        self.check([(302, PORTAL, ""), (302, DIRECT, "")], "recognized_product_link", calls=2)
    def test_loop(self):
        self.check([(302, BASE + "/visit/threadmain/123", "")], "redirect_loop", calls=1)
    def test_denial_stops_host(self):
        denied = set()
        self.check([(429, "", "")], "access_denied", denied, 1)
        self.check([], "blocked_this_run", denied, 0)
    def test_http_and_missing_location(self):
        for status, loc, want in [(200,"","non_redirect_200"),(500,"","non_redirect_http_error"),(302,"","missing_location")]:
            with self.subTest(status=status):
                self.check([(status,loc,"")],want,calls=1)
    def test_ambiguous(self):
        self.check([(302, PORTAL + "?a=" + DIRECT + "&b=https://allegro.pl/oferta/another-56789", "")],
                   "ambiguous_product_links", calls=1)
    def test_query_link(self):
        self.check([(302, PORTAL + "?url=" + DIRECT, "")],"recognized_product_link",calls=1)
    def test_limit(self):
        self.check([(302,PORTAL+str(i),"") for i in range(4)],"redirect_limit",calls=4)
    def test_bad_location(self):
        self.check([(302, "https://[bad", "")], "malformed_location", calls=1)
    def test_network_failure(self):
        self.check([TimeoutError()], "request_error", calls=1)
    def test_invalid_input(self):
        fetch=Mock()
        self.assertEqual(trace(BASE,"../bad",set(),fetch),"invalid_id")
        self.assertEqual(trace(OTHER,"123",set(),fetch),"invalid_portal")
        fetch.assert_not_called()

if __name__ == "__main__":
    unittest.main()
