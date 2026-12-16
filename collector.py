"""Public deal discovery. Portal values are evidence, not verified market prices."""
import argparse
import datetime as dt
import html
import hashlib
import hmac
import json
import math
import os
import re
import time
import urllib.request
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urljoin, parse_qs, urlunsplit
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor

from landed_cost import shipping_limit
from notification_memory import Memory
from signals import count_signals, format_signals, lead_reasons

VERSION = "2.6"
SOURCES = [
    ("PL", "https://www.pepper.pl", "/nowe", "PLN"),
    ("DE", "https://www.mydealz.de", "/new", "EUR"),
]
PORTALS = {"pepper.pl", "www.pepper.pl", "path.pepper.pl",
           "mydealz.de", "www.mydealz.de", "path.mydealz.de"}
SHOPS = {"amazon.pl", "www.amazon.pl", "amazon.de", "www.amazon.de",
         "ibood.com", "www.ibood.com", "allegro.pl", "www.allegro.pl"}
REDIRECTS = {301, 302, 303, 307, 308}
MAX_BODY = 10_000_000

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def safe(url, allowed=None):
    try:
        p = urlsplit(url)
        return bool(p.scheme == "https" and p.hostname and not p.username
                    and not p.password and p.port in (None, 443)
                    and (allowed is None or p.hostname in allowed))
    except (ValueError, TypeError):
        return False

def request(url, allowed, retries=1):
    """No automatic redirect, no requests to arbitrary merchant hosts."""
    if not safe(url, allowed):
        raise ValueError("Disallowed URL")
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "feed-sync-core/" + VERSION})
            with urllib.request.build_opener(NoRedirect()).open(req, timeout=15) as r:
                body = r.read(MAX_BODY + 1)
                if len(body) > MAX_BODY:
                    raise ValueError("Response too large")
                return r.status, "", body.decode("utf-8", errors="replace")
        except HTTPError as e:
            status = e.code
            location = e.headers.get("Location", "")
            retry_after = e.headers.get("Retry-After")
            e.close()
            # Do not retry access denials or rate limits.
            if status in {500, 502, 503, 504} and attempt < retries and not retry_after:
                time.sleep(1)
                continue
            return status, location, ""
        except (URLError, TimeoutError):
            if attempt == retries:
                raise
            time.sleep(1)

def fetch_page(url, allowed):
    seen = set()
    for _ in range(5):
        if url in seen or not safe(url, allowed):
            return 0, ""
        seen.add(url)
        status, location, body = request(url, allowed)
        if status in REDIRECTS and location:
            url = urljoin(url, location)
            continue
        return status, body
    return 0, ""

def numeric(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
        return n if math.isfinite(n) and 0 <= n <= 100_000_000 else None
    except (ValueError, TypeError, OverflowError):
        return None

def clean(value):
    if not isinstance(value, str):
        return ""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())

class Extractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.data = []
        self.ld = []
        self.script = False
        self.jsonld = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.script = True
            self.jsonld = dict(attrs).get("type") == "application/ld+json"
        for _, value in attrs:
            if value and "nextBestPrice" in value:
                self.data.append(value)

    def handle_endtag(self, tag):
        if tag == "script":
            self.script = self.jsonld = False

    def handle_data(self, data):
        if self.script and "nextBestPrice" in data:
            self.data.append(data)
        if self.jsonld:
            self.ld.append(data)

def walk(value, depth=0):
    if depth > 30:
        return
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child, depth + 1)
    elif isinstance(value, str) and value.lstrip().startswith(("{", "[")):
        try:
            yield from walk(json.loads(value), depth + 1)
        except (ValueError, RecursionError):
            pass

def records(data):
    for variant in (data, html.unescape(data)):
        try:
            yield from walk(json.loads(variant))
            return
        except (ValueError, RecursionError):
            pass
    decoder = json.JSONDecoder()
    for m in list(re.finditer(r'\{\s*"', data))[:3000]:
        try:
            obj, _ = decoder.raw_decode(data, m.start())
            yield from walk(obj)
        except (ValueError, RecursionError):
            pass

def activity(item):
    status = str(item.get("status", "")).lower()
    expired = item.get("isExpired")
    if expired is True or status == "expired":
        return "expired"
    if expired is not None and expired is not False:
        return "unknown"
    if status in ("activated", "active") or (not status and expired is False):
        return "active"
    return "unknown"


def listing_signature(item):
    """Compare only within a portal thread. Record size cannot resolve conflicts."""
    return (activity(item), item.get("isLocal") in (True, 1),
            numeric(item.get("price")), numeric(item.get("nextBestPrice")),
            shipping_cost(item), clean(item.get("title")))


def extract_items(body):
    parser = Extractor()
    parser.feed(body)
    items = {}
    for data in parser.data:
        for x in records(data):
            if not all(k in x for k in ("threadId", "price", "nextBestPrice")):
                continue
            ident = str(x["threadId"])
            if re.fullmatch(r"[0-9]{1,15}", ident):
                previous = items.get(ident)
                if previous is None:
                    items[ident] = dict(x)
                elif listing_signature(previous) != listing_signature(x):
                    previous["_conflicting"] = True
    return items

def shipping_cost(item):
    shipping = item.get("shipping")
    if not isinstance(shipping, dict):
        return None
    cost = numeric(shipping.get("price"))
    if shipping.get("isFree") in (True, 1):
        # Conflicting portal fields are not evidence of free delivery.
        return 0.0 if shipping.get("price") is None or cost == 0 else None
    return cost if cost and cost > 0 else None

def discount(price, ref):
    if price is None or ref is None or ref <= 0 or price >= ref:
        return None
    return 100 * (1 - price / ref)

def select(items, country, observations=None):
    stats = dict(conflicting=0, expired=0, unknown=0, local=0, digital=0, missing=0, below=0)
    candidates = []
    for ident, x in items.items():
        if x.get("_conflicting"):
            stats["conflicting"] += 1
            continue
        state = activity(x)
        if state != "active":
            stats[state] += 1
            continue
        if x.get("isLocal") in (True, 1):
            stats["local"] += 1
            continue
        title = clean(x.get("title"))
        if not title:
            stats["missing"] += 1
            continue
        # Avoid broad filters that would discard physical Apple TV or streaming hardware.
        book = re.search(r"\be-?book(?:s|ów|i|a)?\b", title, re.I)
        reader = re.search(r"\bczytnik\w*\s+e-?book|\be-?book[- ]?reader\b", title, re.I)
        if (book and not reader) or re.search(r"mcdonald|kinoticket|steam key|"
                     r"film.*(?:apple\s*tv|prime\s*video)|"
                     r"(?:apple\s*tv|prime\s*video).*(?:film|thriller|4k.*adventskalender)",
                     title, re.I):
            stats["digital"] += 1
            continue
        price = numeric(x.get("price"))
        if observations is not None and price is not None and price > 0:
            observations.append(dict(id=ident, price=price))
        ref = numeric(x.get("nextBestPrice"))
        shipping = shipping_cost(x)
        gross = discount(price, ref)
        flag = bool(re.search(r"preisfehler|błąd cenowy|blad cenowy|"
                              r"price error|preisirrtum|błąd walutowy",
                              title, re.I))
        # Never assume free international delivery. PL shipping is a portal estimate.
        estimated = price + shipping if country == "PL" and price is not None and shipping is not None else None
        net = discount(estimated, ref)
        basis = net if estimated is not None else gross
        # Keep high absolute savings in addition to strong percentage discounts.
        savings = (ref - (estimated if estimated is not None else price)
                   if ref and price is not None else 0)
        floor = 500 if country == "PL" else 120
        if price is None or price <= 0:
            stats["missing"] += 1
            continue
        if not flag and (basis is None or (basis < 50 and not (basis >= 30 and savings >= floor))):
            stats["missing" if gross is None else "below"] += 1
            continue
        candidates.append(dict(id=ident, title=title, price=price, ref=ref,
                               shipping=shipping, estimated=estimated, gross=gross,
                               net=net, flag=flag, country=country))
    candidates.sort(key=lambda x: (x["flag"], x["net"] if x["net"] is not None
                                    else x["gross"] or 0), reverse=True)
    return candidates, stats

def direct_product(url):
    """Recognize known product paths and discard tracking query/fragment only for them."""
    if not safe(url, SHOPS):
        return None
    p = urlsplit(url)
    host = p.hostname
    if host in {"www.amazon.pl", "amazon.pl", "www.amazon.de", "amazon.de"}:
        m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})(?:/|$)", p.path)
        if m:
            return "https://www." + host.removeprefix("www.") + "/dp/" + m.group(1)
    elif host in {"allegro.pl", "www.allegro.pl"}:
        if re.fullmatch(r"/oferta/[^/]+-[0-9]+/?", p.path):
            return urlunsplit(("https", "allegro.pl", p.path, "", ""))
    elif host in {"www.ibood.com", "ibood.com"}:
        if re.search(r"/o/[^/]+/[0-9]+/?$", p.path):
            return urlunsplit(("https", "www.ibood.com", p.path, "", ""))
    return None

def resolve(base, ident):
    if not re.fullmatch(r"[0-9]{1,15}", ident):
        return None, "invalid"
    url = base + "/visit/threadmain/" + ident
    seen = set()
    other_host = None
    for _ in range(4):
        if url in seen or not safe(url, PORTALS):
            break
        seen.add(url)
        status, location, _ = request(url, PORTALS, retries=0)
        if status not in REDIRECTS or not location:
            break
        target = urljoin(url, location)
        values = [target]
        for group in parse_qs(urlsplit(target).query, max_num_fields=100).values():
            values.extend(group)
        for value in values:
            direct = direct_product(value)
            if direct:
                return direct, urlsplit(direct).hostname
            if safe(value) and urlsplit(value).hostname not in PORTALS:
                other_host = "other"
        url = target
    return None, other_host or "unresolved"

def shop_evidence(body, expected, currency, expected_asin=None):
    if re.search(r"validateCaptcha|Robot Check|automated access to amazon data", body, re.I):
        return "blocked"
    parser = Extractor()
    parser.feed(body)
    # Restrict to explicit Product-associated Offer, reject ambiguous variants.
    found = []
    products = 0
    for data in parser.ld:
        try:
            for node in walk(json.loads(data)):
                if node.get("@type") not in ("Product", "https://schema.org/Product"):
                    continue
                products += 1
                if products > 1 or node.get("hasVariant"):
                    return "ambiguous"
                offers = node.get("offers", [])
                if isinstance(offers, dict):
                    offers = [offers]
                if not isinstance(offers, list):
                    continue
                if len(offers) > 1:
                    return "ambiguous"
                for offer in offers:
                    if not isinstance(offer, dict) or offer.get("@type") not in ("Offer", "https://schema.org/Offer"):
                        continue
                    p = numeric(offer.get("price"))
                    if p and offer.get("priceCurrency") == currency:
                        found.append((p, str(offer.get("availability", "")), node.get("asin")))
        except (ValueError, RecursionError):
            continue
    if not found:
        return "no_structured_offer"
    if len(found) != 1:
        return "ambiguous"
    price, availability, asin = found[0]
    if expected_asin:
        if not asin:
            return "variant_unconfirmed"
        if asin != expected_asin:
            return "variant_mismatch"
    if availability not in ("InStock", "https://schema.org/InStock", "http://schema.org/InStock"):
        return "stock_unconfirmed"
    if expected is None or abs(price - expected) > 0.02:
        return "price_mismatch"
    # Even a matching ASIN says nothing about delivery or independent market value.
    return "asin_price_stock_signal" if expected_asin else "price_stock_signal"

def shop_check(url, expected, currency, denied):
    if not url:
        return "unresolved"
    host = urlsplit(url).hostname
    if host in denied:
        return "blocked_this_run"
    try:
        status, body = fetch_page(url, {host})
        if status in (401, 403, 429):
            denied.add(host)
            return "HTTP " + str(status)
        if status != 200:
            return "HTTP " + str(status)
        asin = None
        if host in {"www.amazon.pl", "www.amazon.de", "amazon.pl", "amazon.de"}:
            canonical = direct_product(url)
            if not canonical:
                return "variant_unconfirmed"
            asin = canonical.rsplit("/", 1)[1]
        result = shop_evidence(body, expected, currency, asin)
        if result == "blocked":
            denied.add(host)
        return result
    except (URLError, TimeoutError, ValueError):
        return "network_or_parse_error"

def fmt(value, currency=""):
    return "?" if value is None else f"{value:.2f} {currency}".strip()

def publication_age(item, now):
    """Age in seconds, accepting only explicit publication times."""
    stamps = []
    for field in ("publishedAt", "datePublished", "publishedAtTimestamp"):
        raw = item.get(field)
        if raw is None:
            continue
        try:
            if re.fullmatch(r"[0-9]{10}([0-9]{3})?", str(raw)):
                stamp = int(raw) / (1000 if len(str(raw)) == 13 else 1)
            elif isinstance(raw, str):
                parsed = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    return None
                stamp = parsed.timestamp()
            else:
                return None
        except (ValueError, OverflowError, OSError):
            return None
        if not 0 < stamp <= now:
            return None
        stamps.append(stamp)
    if stamps and max(stamps) - min(stamps) < 1:
        return now - min(stamps)
    return None


def publication_summary(items, now):
    ages = [publication_age(x, now) for x in items if not x.get("_conflicting")]
    valid = [age for age in ages if age is not None]
    if not valid:
        return "unknown"
    newest = min(valid)
    bucket = "within15m" if newest <= 900 else "within1h" if newest <= 3600 else "over1h"
    return f"{bucket} dated {len(valid)}/{len(items)}"


def collect(source):
    country, base, path, currency = source
    status, body = fetch_page(base + path, PORTALS)
    if status != 200:
        return {"country": country, "ok": False, "reason": "HTTP " + str(status)}
    items = extract_items(body)
    if not items:
        return {"country": country, "ok": False, "reason": "no_records"}
    if not any(not x.get("_conflicting") and clean(x.get("title")) and numeric(x.get("price"))
               for x in items.values()):
        return {"country": country, "ok": False, "reason": "no_usable_records",
                "records": len(items)}
    observations = []
    candidates, stats = select(items, country, observations)
    return dict(country=country, base=base, currency=currency, ok=True,
                publication=publication_summary(items.values(), time.time()),
                records=len(items), candidates=candidates, stats=stats, observations=observations,
                signals=safe_signals(items.values(), country), leads=safe_leads(items, country))


def safe_leads(items, country):
    """Leads for owner notification; never logged. Any error yields no leads."""
    try:
        leads = []
        for ident, item in items.items():
            reasons = lead_reasons(item, country)
            if reasons:
                leads.append(dict(id=ident, title=clean(item.get("title")), price=numeric(item.get("price")),
                                  ref=numeric(item.get("nextBestPrice")), reasons=reasons))
        return leads
    except Exception:
        return []


def safe_signals(items, country):
    """Measurement must never fail a scan: any error yields no counts."""
    try:
        return count_signals(items, country)
    except Exception:
        return None

def collect_safe(source):
    try:
        return collect(source)
    except Exception as e:
        return {"country": source[0], "ok": False, "reason": type(e).__name__}

def report(results, inspect=True):
    lines = ["KOLEKTOR " + VERSION + " | DIAGNOSTYKA",
             "Ceny porownawcze portalu nie sa niezalezna weryfikacja.",
             "Zweryfikowane okazje: 0 (brak niezaleznego zrodla ceny i dostawy)."]
    denied = set()
    for result in results:
        lines.extend(["", result["country"]])
        if not result["ok"]:
            lines.append("BLAD ZRODLA: " + result["reason"])
            continue
        lines.append("Rekordy: " + str(result["records"]))
        lines.append("Kandydaci: " + str(len(result["candidates"])))
        lines.append("Filtry: " + ", ".join(f"{k}={v}" for k, v in result["stats"].items()))
        if not inspect:
            continue
        c = result["currency"]
        for item in result["candidates"][:5]:
            try:
                url, host = resolve(result["base"], item["id"])
                check = shop_check(url, item["price"], c, denied)
            except Exception:
                host, check = "unresolved", "error"
            lines.extend(["", item["title"][:140],
                          "ID: " + item["id"] + " | " + host,
                          "Cena: " + fmt(item["price"], c) + " / por.: " + fmt(item["ref"], c),
                          "Rabat portalu: " + fmt(item["gross"], "%"),
                          "Dostawa wg portalu: " + fmt(item["shipping"], c),
                          "Kontrola sklepu: " + check])
            if item["estimated"] is not None:
                lines.append("Szacunek z dostawa: " + fmt(item["estimated"], c) +
                             " | rabat: " + fmt(item["net"], "%"))
            if item["price"] is not None and item["ref"] is not None and item["ref"] > 0:
                limit = shipping_limit(item["price"], item["ref"], 50)
                lines.append("Limit doplat do 50% rabatu wg ceny portalu: " +
                             (fmt(limit, c) if limit is not None else "brak"))
            if result["country"] == "DE":
                lines.append("Dostawa do PL: NIEPOTWIERDZONA")
                lines.append("Limit EUR nie uwzglednia polskiej ceny rynkowej ani kursu.")
    return "\n".join(lines)

def send(text):
    token = os.environ.get("BOT_TOKEN", "")
    chat = os.environ.get("CHAT_ID", "")
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or not re.fullmatch(r"[0-9]+", chat):
        raise ValueError("Missing or invalid notification configuration")
    # Keep secrets, product details and response bodies out of Actions logs.
    for i in range(0, len(text), 3500):
        req = urllib.request.Request(
            "https://api.telegram.org/bot" + token + "/sendMessage",
            data=json.dumps({"chat_id": chat, "text": text[i:i+3500],
                             "link_preview_options": {"is_disabled": True}}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            if not json.load(r).get("ok"):
                raise RuntimeError("Notification failed")


def observe_candidates(results, memory):
    """Report only aggregate observations, not notifications or verified deals."""
    counts = dict(new=0, lower_band=0, unchanged=0, unknown=0)
    for result in results:
        if not result["ok"]:
            continue
        for item in result.get("observations", result["candidates"]):
            # Do not mix estimated total with item-only price across runs.
            outcome = memory.observe(result["country"], item["id"], item["price"])
            counts[outcome] += 1
    return counts

LEADS_PER_HOUR = 5


def lead_message(result, lead):
    c = result["currency"]
    lines = ["Feed-Sync • trop " + result["country"], lead["title"][:140],
             "Cena: " + fmt(lead["price"], c) + " / por.: " + fmt(lead["ref"], c)]
    if lead["price"] and lead["ref"] and lead["price"] > 0:
        lines[-1] += f" (×{lead['ref'] / lead['price']:.2f})"
    lines += ["Sygnały: " + ", ".join(lead["reasons"]),
              result["base"] + "/visit/threadmain/" + lead["id"],
              "Trop do sprawdzenia, nie zweryfikowana okazja."]
    return "\n".join(lines)


def notify_leads(results, memory, sender=None, hour=None):
    """Send each lead once (opaque memory), at most LEADS_PER_HOUR per clock hour.
    A failed send is not remembered, so the lead is retried in the next scan."""
    sender = sender or send
    hour = hour if hour is not None else int(time.time() // 3600)
    counts = dict(sent=0, limited=0, failed=0)
    for result in results:
        if not result.get("ok"):
            continue
        for lead in result.get("leads") or []:
            source = "lead:" + result["country"]
            if not memory.eligible(source, lead["id"], lead["price"]):
                continue
            slot = next((n for n in range(LEADS_PER_HOUR)
                         if memory.eligible("rate", f"{hour}:{n}", 1)), None)
            if slot is None:
                counts["limited"] += 1
                continue
            try:
                sender(lead_message(result, lead))
            except Exception:
                counts["failed"] += 1
                continue
            memory.mark_sent(source, lead["id"], lead["price"])
            memory.mark_sent("rate", f"{hour}:{slot}", 1)
            counts["sent"] += 1
    return counts


def restored_run(memory, matched_key):
    """Only expose public run identifiers after authenticating live entries."""
    match = re.fullmatch(r"observations-v1-([1-9][0-9]*)-([1-9][0-9]*)", matched_key)
    if memory.entries and match:
        return "-".join(match.groups())
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scan-only", action="store_true", help="No Telegram; aggregate source health only")
    parser.add_argument("--observe-state", help="Authenticated observation state file; scan only")
    parser.add_argument("--notify-leads", action="store_true",
                        help="With --observe-state: send new leads to Telegram (counts only in logs)")
    args = parser.parse_args()
    if args.observe_state and not args.scan_only:
        parser.error("--observe-state requires --scan-only")
    if args.notify_leads and not args.observe_state:
        parser.error("--notify-leads requires --observe-state")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(collect_safe, SOURCES))
    for result in results:
        print(result["country"], "OK" if result["ok"] else "FAILED " + result["reason"],
              "records", result.get("records", 0), "candidates", len(result.get("candidates", [])))
        if result["ok"] and result.get("signals") is not None:
            # Aggregate counts only: no identifiers, titles, prices or links in public logs.
            print(format_signals(result["country"], result["signals"]))
    if args.scan_only and not args.observe_state:
        summary = " | ".join(
            f"{r['country']} {r['publication']} priced {len(r['observations'])} "
            f"candidates {len(r['candidates'])}" if r["ok"] else f"{r['country']} failed"
            for r in results)
        print("Newest publication", summary)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                print("publication=" + summary, file=output)
    if args.observe_state:
        try:
            token = os.environ.get("OBSERVATION_SECRET", "")
            if len(token) < 16:
                raise ValueError("Missing state key")
            key = hmac.new(token.encode(), b"feed-sync-core:observations:v1", hashlib.sha256).digest()
            memory = Memory(args.observe_state, key)
            restored = restored_run(memory, os.environ.get("RESTORED_KEY", ""))
            counts = observe_candidates(results, memory)
            leads = notify_leads(results, memory) if args.notify_leads else None
            memory.save()
            if restored and os.environ.get("GITHUB_OUTPUT"):
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                    print("restored=" + restored, file=output)
            print("Observation totals", " ".join(f"{k}={v}" for k, v in counts.items()))
            if leads is not None:
                print("Leads", " ".join(f"{k}={v}" for k, v in leads.items()))
        except Exception:
            print("Observation state unavailable; no cache update")
            return 1
    if not args.scan_only:
        try:
            send(report(results))
        except Exception:
            print("Notification failed")
            return 1
    return 0 if all(r["ok"] for r in results) else 1

if __name__ == "__main__":
    raise SystemExit(main())
