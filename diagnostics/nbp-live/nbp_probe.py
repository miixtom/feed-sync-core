"""Isolated NBP EUR/PLN reference-rate prototype. No integration or caching."""
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from urllib.request import Request, build_opener, HTTPRedirectHandler

URL = 'https://api.nbp.pl/api/exchangerates/rates/a/eur/?format=json'
MAX_BYTES = 16384

@dataclass(frozen=True)
class Rate:
    mid: Decimal
    effective_date: date
    table_no: str


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('Duplicate JSON field')
        obj[key] = value
    return obj


def reject_constant(value):
    raise ValueError('Nonfinite JSON number')


def parse_rate(raw, as_of):
    if type(raw) is not bytes or len(raw) > MAX_BYTES or type(as_of) is not date:
        raise ValueError('Invalid input')
    data = json.loads(raw.decode('utf-8'), parse_float=Decimal,
                      parse_int=Decimal, parse_constant=reject_constant,
                      object_pairs_hook=unique_object)
    if not isinstance(data, dict) or data.get('table') != 'A' or data.get('code') != 'EUR':
        raise ValueError('Wrong table or currency')
    rates = data.get('rates')
    if not isinstance(rates, list) or len(rates) != 1 or not isinstance(rates[0], dict):
        raise ValueError('Expected exactly one rate')
    row = rates[0]
    mid, day, number = row.get('mid'), row.get('effectiveDate'), row.get('no')
    if type(mid) is not Decimal or not mid.is_finite() or not Decimal('0.01') <= mid <= Decimal('100'):
        raise ValueError('Invalid rate')
    if mid.as_tuple().exponent < -8:
        raise ValueError('Excess precision')
    if type(day) is not str or type(number) is not str or not number.strip():
        raise ValueError('Missing provenance')
    effective = date.fromisoformat(day)
    if effective.isoformat() != day or not 0 <= (as_of - effective).days <= 3:
        raise ValueError('Future or stale rate')
    return Rate(mid, effective, number)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_rate(as_of, opener=None):
    opener = opener if opener is not None else build_opener(NoRedirect())
    req = Request(URL, headers={'Accept': 'application/json'})
    with opener.open(req, timeout=5) as response:
        if response.status != 200 or response.geturl() != URL:
            raise ValueError('Unexpected HTTP response')
        if response.headers.get_content_type() != 'application/json':
            raise ValueError('Unexpected content type')
        raw = response.read(MAX_BYTES + 1)
    return parse_rate(raw, as_of)
