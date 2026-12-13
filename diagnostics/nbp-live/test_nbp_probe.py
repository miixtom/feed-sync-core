import json
import unittest
from datetime import date, datetime
from decimal import Decimal
from email.message import Message
from unittest.mock import Mock, MagicMock
from nbp_probe import URL, MAX_BYTES, NoRedirect, parse_rate, fetch_rate

DAY = date(2026, 12, 14)
GOOD = b'{"table":"A","code":"EUR","rates":[{"no":"001/A/NBP/2026","effectiveDate":"2026-12-11","mid":4.2500}]}'

class Tests(unittest.TestCase):
    def test_exact_decimal_weekend(self):
        self.assertEqual(parse_rate(GOOD, DAY).mid, Decimal('4.2500'))
    def test_same_day(self):
        self.assertEqual(parse_rate(GOOD, date(2026,12,11)).effective_date, date(2026,12,11))
    def test_age(self):
        for day in (date(2026,12,10), date(2026,12,15), datetime(2026,12,14)):
            with self.subTest(day=day), self.assertRaises(ValueError): parse_rate(GOOD, day)
    def test_currency_table(self):
        for raw in (GOOD.replace(b'EUR',b'USD'), GOOD.replace(b'"A"',b'"C"')):
            with self.subTest(raw=raw), self.assertRaises(ValueError): parse_rate(raw,DAY)
    def test_bad_rate(self):
        for val in (b'0',b'-1',b'1000',b'true',b'null',b'"4.25"',b'NaN',b'Infinity',b'4.250000001',b'1e99999'):
            with self.subTest(val=val), self.assertRaises(ValueError): parse_rate(GOOD.replace(b'4.2500',val),DAY)
    def test_malformed(self):
        for raw in (b'{}',b'[]',b'bad',b'\xff',GOOD.replace(b'"mid":',b'"mid":4.1,"mid":'), GOOD.replace(b'2026-12-11',b'20261211'),GOOD.replace(b'001/A/NBP/2026',b''),b' '* (MAX_BYTES+1)):
            with self.subTest(raw=raw[:80]), self.assertRaises(ValueError): parse_rate(raw,DAY)
    def test_cardinality(self):
        for rates in ([],[{},{}],{},[None]):
            raw=json.dumps({'table':'A','code':'EUR','rates':rates}).encode()
            with self.subTest(rates=rates), self.assertRaises(ValueError): parse_rate(raw,DAY)
    def mock_response(self,status=200,url=URL,mime='application/json',raw=GOOD):
        response=MagicMock(); response.__enter__.return_value=response
        response.status=status; response.geturl.return_value=url
        response.headers=Message(); response.headers['Content-Type']=mime
        response.read.return_value=raw
        opener=Mock(); opener.open.return_value=response
        return opener,response
    def test_fetch(self):
        opener,response=self.mock_response(); self.assertEqual(fetch_rate(DAY,opener).mid,Decimal('4.25'))
        self.assertEqual(opener.open.call_args.kwargs['timeout'],5)
        response.read.assert_called_once_with(MAX_BYTES+1)
    def test_http_errors(self):
        for kwargs in ({'status':429},{'url':'https://example.com'},{'mime':'text/html'},{'raw':b' '* (MAX_BYTES+1)}):
            opener,_=self.mock_response(**kwargs)
            with self.subTest(kwargs=str(kwargs)[:80]), self.assertRaises(ValueError): fetch_rate(DAY,opener)
    def test_network_failure(self):
        opener=Mock(); opener.open.side_effect=TimeoutError
        with self.assertRaises(TimeoutError): fetch_rate(DAY,opener)
    def test_redirect_denied(self):
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,'',{},'https://example.com'))

if __name__ == '__main__': unittest.main()
