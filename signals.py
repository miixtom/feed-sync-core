"""Aggregate per-scan signal counts for measurement only.

Counts how many usable listings on one new-listings page look like a possible
currency mix-up, a multi-buy offer or a returns/open-box offer. The output is
a set of integers per country: no identifiers, titles, prices or links, and no
notification. A count is a lead frequency, not a verified deal.

Currency band (PL only): an EUR amount entered as PLN makes the listing price
about 1/EURPLN of the portal comparison price. With EUR/PLN assumed between
4.0 and 4.6 and a +/-25% spread of the comparison price, the ratio
price / comparison falls between 1/(4.6*1.25) and 1/(4.0*0.75). Genuine
67-83% discounts fall into the same band, so the band alone is not evidence.
"""
import re

FX_LOW = 1 / (4.6 * 1.25)
FX_HIGH = 1 / (4.0 * 0.75)

FX_WORDS = re.compile(
    r"b[łl][ąa]d\s+(?:cenow|walutow)|przewalutow|pomy[łl]k\w*\s+(?:w\s+)?cen|"
    r"price\s+error|preis(?:fehler|irrtum)|w[äa]hrungsfehler|umrechnungsfehler|"
    r"falsche\s+w[äa]hrung", re.I)
MULTI_BUY = re.compile(
    r"\b2\s*(?:za|w\s+cenie)\s*(?:1|jednego)\b|\bdrugi\w*\s+(?:gratis|za\s+(?:1|grosz))|"
    r"\b3\s*za\s*2\b|\b2\s*f[üu]r\s*1\b|\b3\s*f[üu]r\s*2\b|\b2\s+zum\s+preis\s+von\s+(?:1|einem)\b|"
    r"\bzweite[snr]?\s+gratis\b", re.I)
RETURNS = re.compile(
    r"\bwarehouse\b|amazon\s+resale|okazje\s+magazynowe|\bb-ware\b|\bpowystawow\w*|"
    r"\bzwrot(?:y|ów)\s+amazon", re.I)
# German words typical for product titles copied from amazon.de (hypothesis:
# listings copied in bulk are where EUR/PLN mix-ups occur).
DE_TITLE = re.compile(r"\b(?:damen|herren|kinder|gef[üu]ttert|wasserdicht|f[üu]r|mit|und)\b", re.I)
MERCHANT_KEYS = ("merchant", "merchantName", "merchantUrlName", "shop", "shopName")


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and number not in (float("inf"), float("-inf")) else None


def _active(item):
    if not isinstance(item, dict) or item.get("_conflicting"):
        return False
    if item.get("isExpired") in (True, 1) or str(item.get("status", "")).lower() in ("expired", "deleted"):
        return False
    return item.get("isLocal") not in (True, 1)


def _merchant_text(item):
    """Return merchant text if any known merchant field is present, else None."""
    for key in MERCHANT_KEYS:
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value
        if isinstance(value, dict):
            parts = [v for k, v in value.items() if isinstance(v, str)
                     and k in ("merchantName", "merchantUrlName", "name", "urlName")]
            if parts:
                return " ".join(parts)
    return None


def item_flags(item, country):
    """Flags of one listing, or None when the listing is not usable."""
    if not _active(item):
        return None
    title = item.get("title") if isinstance(item.get("title"), str) else ""
    price, ref = _number(item.get("price")), _number(item.get("nextBestPrice"))
    if not title or price is None or price <= 0:
        return None
    merchant = _merchant_text(item)
    amazon = merchant is not None and "amazon" in merchant.lower()
    band = country == "PL" and ref is not None and ref > 0 and FX_LOW <= price / ref <= FX_HIGH
    return dict(merchant_field=merchant is not None, amazon=amazon, fx_band=band,
                fx_band_amazon=band and amazon, fx_word=bool(FX_WORDS.search(title)),
                multi_buy=bool(MULTI_BUY.search(title)), returns=bool(RETURNS.search(title)),
                de_title=country == "PL" and bool(DE_TITLE.search(title)))


def count_signals(items, country):
    counts = dict(usable=0, fx_band=0, fx_word=0, multi_buy=0, returns=0,
                  merchant_field=0, amazon=0, fx_band_amazon=0, de_title=0)
    for item in items:
        flags = item_flags(item, country)
        if flags is None:
            continue
        counts["usable"] += 1
        for key, value in flags.items():
            counts[key] += value
    return counts


# Lead rule (owner decision 16 XII, adapted to measured data: German titles do not
# occur on the Polish portal, so the currency band is paired with an Amazon merchant).
LEAD_REASONS = (("fx_word", "słowa błędu ceny"), ("fx_band_amazon", "pasmo kursowe + Amazon"),
                ("multi_buy", "2 za 1"), ("returns", "zwroty/powystawowe"))


def lead_reasons(item, country):
    flags = item_flags(item, country)
    if flags is None:
        return []
    reasons = [label for key, label in LEAD_REASONS if flags[key]]
    if flags["fx_band"] and flags["de_title"] and not flags["fx_band_amazon"]:
        reasons.append("pasmo kursowe + tytuł DE")
    return reasons


def format_signals(country, counts):
    return "Signals " + country + " " + " ".join(f"{k}={int(v)}" for k, v in counts.items())
