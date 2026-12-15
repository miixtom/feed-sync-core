import unittest
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal as D

from price_anomaly import CatalogIdentity, Offer, compare


class PriceComparisonTests(unittest.TestCase):
    def setUp(self):
        self.pl = Offer("shoe-a", "black-43", "new", 1, "PLN", D("140"),
                        identity_verified=True)
        self.de = replace(self.pl, currency="EUR")
        self.day = date(2026, 12, 14)
        # Synthetic independent fixture; do not derive it from tested offers.
        self.catalog = frozenset(
            [CatalogIdentity("shoe-a", "black-43", c, 1) for c in
             ("new", "used", "used-like-new", "used-very-good", "used-good",
              "used-acceptable", "refurbished", "open-box")] +
            [CatalogIdentity(code, "black-43", "new", 1) for code in
             ("ND", "N-D", "UNKNOWN-123", "MISSING-01", "BRaK-42")] +
            [CatalogIdentity("shoe-a", code, "new", 1) for code in
             ("ND", "N-D", "sku:123", "size/43", "x" * 128)])

    def check_pair(self, **changes):
        args = dict(pl=self.pl, de=self.de, pln_per_eur=D("4.25"),
                    rate_day=self.day, as_of=self.day, verified_catalog=self.catalog)
        return compare(**(args | changes))

    def test_numeric_match_is_only_a_candidate(self):
        result = self.check_pair(rate_day=self.day - timedelta(days=3))
        self.assertEqual(result.reference_pln, D("595.00"))
        self.assertEqual(result.difference_pct, D("76.47"))
        self.assertTrue(result.possible_currency_mixup)

    def test_equivalent_and_discounted_prices(self):
        for price, gap in [("595", "0"), ("140.01", "76.47"), ("714", "-20")]:
            result = self.check_pair(pl=replace(self.pl, price=D(price)))
            self.assertFalse(result.possible_currency_mixup)
            self.assertEqual(result.difference_pct, D(gap))
        self.assertFalse(self.check_pair(pln_per_eur=D("1")).possible_currency_mixup)

    def test_unmatched_and_unknown(self):
        for patch in [dict(product="shoe-b"), dict(variant="black-42"),
                      dict(condition="used"), dict(units=2), dict(units=True),
                      dict(currency="PLN")]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.check_pair(de=replace(self.de, **patch))
        for patch in [dict(product=" "), dict(variant=None), dict(condition=""), dict(units=0)]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.check_pair(pl=replace(self.pl, **patch), de=replace(self.de, **patch))

    def test_placeholders_never_confirm_identity(self):
        for field in ("product", "variant", "condition"):
            for value in ("unknown", "N/A", "?", " UnKnown ", "n / a", "—", "Ｎ／Ａ",
                          "brak danych", "not specified", "n.d.", "missing",
                          "nicht verfügbar", "nieznany", "unknown value",
                          "  BRAK DANYCH ", "Ｎ．Ｄ．", "N. d.", "nicht verfu\u0308gbar",
                          "nieznana", "nieznane", "keine Angabe", "not provided"):
                patch = {field: value}
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.check_pair(pl=replace(self.pl, **patch), de=replace(self.de, **patch))

    def test_canonical_identity_contract(self):
        missing = ("not known", "unavailable", "unknown condition", "nicht bekannt",
                   "nie określono", "brak wartości", "not-known", "unknown_condition")
        for field in ("product", "variant", "condition"):
            for value in missing:
                patch = {field: value}
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.check_pair(pl=replace(self.pl, **patch), de=replace(self.de, **patch))
        for field in ("product", "variant"):
            for value in ("a title with spaces", "x\n", "é123", "x" * 129):
                patch = {field: value}
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.check_pair(pl=replace(self.pl, **patch), de=replace(self.de, **patch))
        for condition in ("not-assessed", "unknown-v2", "NEW", "new "):
            with self.subTest(condition=condition), self.assertRaises(ValueError):
                self.check_pair(pl=replace(self.pl, condition=condition),
                                de=replace(self.de, condition=condition))
        for condition in ("new", "used", "used-like-new", "used-very-good", "used-good",
                          "used-acceptable", "refurbished", "open-box"):
            with self.subTest(condition=condition):
                self.assertTrue(self.check_pair(pl=replace(self.pl, condition=condition),
                                               de=replace(self.de, condition=condition)).possible_currency_mixup)
        for code in ("ND", "N-D", "sku:123", "size/43", "x" * 128):
            with self.subTest(code=code):
                self.assertTrue(self.check_pair(pl=replace(self.pl, variant=code),
                                               de=replace(self.de, variant=code)).possible_currency_mixup)

    def test_marker_fragments_do_not_invalidate_catalog_codes(self):
        for code in ("ND", "N-D", "UNKNOWN-123", "MISSING-01", "BRaK-42"):
            with self.subTest(code=code):
                result = self.check_pair(pl=replace(self.pl, product=code),
                                         de=replace(self.de, product=code))
                self.assertTrue(result.possible_currency_mixup)

    def test_requires_explicit_verification_of_both_offers(self):
        unverified = Offer("shoe-a", "black-43", "new", 1, "PLN", D("140"))
        with self.assertRaises(ValueError):
            self.check_pair(pl=unverified)
        for flag in (False, None, 1, "true"):
            for side, offer in (("pl", self.pl), ("de", self.de)):
                with self.subTest(side=side, flag=flag), self.assertRaises(ValueError):
                    self.check_pair(**{side: replace(offer, identity_verified=flag)})

    def test_normalization_does_not_merge_different_catalog_codes(self):
        with self.assertRaises(ValueError):
            self.check_pair(de=replace(self.de, product="shoea"))

    def test_invalid_rate_dates(self):
        for day in [None, self.day - timedelta(days=4), self.day + timedelta(days=1)]:
            with self.assertRaises(ValueError):
                self.check_pair(rate_day=day)

    def test_catalog_pack_size_validated_before_deduplication(self):
        # True, 1.0 and Decimal("1") all hash and compare equal to int 1.
        for invalid in (True, False, 1.0, D("1"), "1", None, 0, -1):
            with self.subTest(units=invalid), self.assertRaises(ValueError):
                CatalogIdentity("shoe-a", "black-43", "new", invalid)
        pair = CatalogIdentity("shoe-a", "black-43", "new", 2)
        result = self.check_pair(pl=replace(self.pl, units=2),
                                 de=replace(self.de, units=2),
                                 verified_catalog=frozenset({pair}))
        self.assertTrue(result.possible_currency_mixup)

    def test_catalog_evidence_required(self):
        for catalog in (None, frozenset(), set(self.catalog),
                        frozenset({CatalogIdentity("shoe-a", "black-43", "new", 2)}),
                        frozenset({CatalogIdentity("shoe-a", "black-42", "new", 1)})):
            with self.subTest(catalog=catalog), self.assertRaises(ValueError):
                self.check_pair(verified_catalog=catalog)
        self.assertTrue(self.check_pair().possible_currency_mixup)

    def test_unregistered_tokens_fail_closed(self):
        for field in ("product", "variant"):
            for token in ("TBD", "undefined", "nil", "not-found", "not-confirmed",
                          "no-data", "N/D", "placeholder-v7", "B012345678", "XYZ-987"):
                patch = {field: token}
                with self.subTest(field=field, token=token), self.assertRaises(ValueError):
                    self.check_pair(pl=replace(self.pl, **patch), de=replace(self.de, **patch))

    def test_independent_catalog_matches_all_fields_not_just_product(self):
        # All offer fields agree, but a different variant/condition/pack is registered.
        for identity in (CatalogIdentity("shoe-b", "black-43", "new", 1),
                         CatalogIdentity("shoe-a", "black-42", "new", 1),
                         CatalogIdentity("shoe-a", "black-43", "used", 1),
                         CatalogIdentity("shoe-a", "black-43", "new", 2)):
            with self.subTest(identity=identity), self.assertRaises(ValueError):
                self.check_pair(verified_catalog=frozenset({identity}))

    def test_bad_amounts(self):
        for value in [None, True, D("0"), D("-1"), D("NaN"), D("Infinity")]:
            for args in [dict(pln_per_eur=value), dict(de=replace(self.de, price=value)),
                         dict(pl=replace(self.pl, price=value))]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    self.check_pair(**args)
        with self.assertRaises(ValueError):
            self.check_pair(pl=replace(self.pl, price=D("140.001")))
