import os, json, re, html, math
import urllib.request
from urllib.error import HTTPError
from urllib.parse import urlsplit, parse_qs
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

opener = urllib.request.build_opener(NoRedirect())

def fetch(url, follow=False):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "feed-sync-core/2.1"}
    )

    handler = (
        urllib.request.urlopen
        if follow else opener.open
    )

    with handler(req, timeout=20) as r:
        return r.read(10000000).decode(
            "utf-8", errors="replace"
        )

def numeric(value):
    try:
        if isinstance(value, bool):
            return None
        n = float(value)
        return n if math.isfinite(n) and n >= 0 else None
    except (ValueError, TypeError):
        return None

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
            self.jsonld = (
                dict(attrs).get("type")
                == "application/ld+json"
            )
        for key, value in attrs:
            if value and "nextBestPrice" in value:
                self.data.append(value)

    def handle_endtag(self, tag):
        if tag == "script":
            self.script = False
            self.jsonld = False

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

    elif isinstance(value, str):
        if value.lstrip().startswith(("{", "[")):
            try:
                yield from walk(
                    json.loads(value), depth + 1
                )
            except Exception:
                pass

def records(data):
    try:
        yield from walk(json.loads(data))
        return
    except Exception:
        pass

    decoder = json.JSONDecoder()

    for m in list(re.finditer(
        r'\{\s*"', data
    ))[:3000]:
        try:
            obj, _ = decoder.raw_decode(
                data, m.start()
            )
            yield from walk(obj)
        except Exception:
            pass

def safe(url):
    try:
        p = urlsplit(url)
        return (
            p.scheme == "https"
            and p.hostname
            and not p.username
            and not p.password
            and p.port in (None, 443)
        )
    except Exception:
        return False

def resolve(base, ident):
    try:
        fetch(
            base + "/visit/threadmain/" + ident,
            follow=False
        )

    except HTTPError as e:
        if e.code not in (301, 302, 303, 307, 308):
            return None

        location = e.headers.get("Location", "")
        urls = []

        for values in parse_qs(
            urlsplit(location).query
        ).values():
            for value in values:
                if safe(value):
                    p = urlsplit(value)

                    if (
                        not p.hostname.endswith((
                            "pepper.pl", "mydealz.de"
                        ))
                        and p.path not in ("", "/")
                    ):
                        urls.append(value)

        return urls[0] if urls else None

    except Exception:
        pass

    return None

allowed = {
    "www.amazon.pl", "amazon.pl",
    "www.amazon.de", "amazon.de",
    "www.ibood.com", "ibood.com",
    "allegro.pl", "www.allegro.pl"
}

def shop_check(url, price, currency):
    if not url or not safe(url):
        return "Brak adresu"

    host = urlsplit(url).hostname

    if host not in allowed:
        return "Sklep poza lista testowa"

    try:
        body = fetch(url, follow=False)

        if re.search(
            r'validateCaptcha|Robot Check|'
            r'automated access to amazon data',
            body, re.I
        ):
            return "Blokada automatycznego dostepu"

        parser = Extractor()
        parser.feed(body)

        found = []

        for data in parser.ld:
            try:
                for node in walk(json.loads(data)):
                    kind = str(node.get("@type", ""))

                    if kind not in (
                        "Offer",
                        "https://schema.org/Offer"
                    ):
                        continue

                    p = numeric(node.get("price"))
                    c = node.get("priceCurrency")
                    a = str(
                        node.get("availability", "")
                    )

                    if p is not None and c == currency:
                        found.append((p, a))

            except Exception:
                pass

        if not found:
            return "Brak jednoznacznych danych cenowych"

        prices = {p for p, a in found}

        if len(prices) != 1:
            return "Wiele cen lub wariantow"

        actual = prices.pop()

        if not any(
            a.endswith("/InStock") or a == "InStock"
            for p, a in found
        ):
            return (
                "Cena " + str(actual)
                + "; brak potwierdzenia stanu"
            )

        if (
            price is not None
            and abs(actual - price) <= 0.02
        ):
            return "Cena zgodna; dostawa niezweryfikowana"

        return (
            "Cena sklepu: "
            + str(actual) + " " + currency
        )

    except HTTPError as e:
        return "HTTP " + str(e.code)

    except Exception as e:
        return type(e).__name__

def collect(source):
    country, base, path, currency = source

    try:
        parser = Extractor()

        parser.feed(
            fetch(base + path, follow=True)
        )

        items = {}

        for data in parser.data:
            for x in records(data):

                if not all(
                    k in x for k in (
                        "threadId",
                        "price",
                        "nextBestPrice"
                    )
                ):
                    continue

                ident = str(x["threadId"])

                if ident.isdigit():
                    if (
                        ident not in items
                        or len(x) > len(items[ident])
                    ):
                        items[ident] = x

        candidates = []

        for ident, x in items.items():

            if x.get("isExpired") is True:
                continue

            if (
                x.get("isExpired") is not False
                and x.get("status") != "Activated"
            ):
                continue

            if x.get("isLocal") in (True, 1):
                continue

            title = html.unescape(
                str(x.get("title", ""))
            )

            title = " ".join(
                re.sub(r"<[^>]*>", " ", title).split()
            )

            if re.search(
                r"mcdonald|apple\s*tv|prime\s*video|"
                r"kinoticket|streaming|steam key|ebook",
                title, re.I
            ):
                continue

            price = numeric(x.get("price"))
            ref = numeric(x.get("nextBestPrice"))

            shipping = x.get("shipping")
            delivery = None

            if isinstance(shipping, dict):

                if shipping.get("isFree") in (True, 1):
                    delivery = 0.0

                else:
                    delivery = numeric(
                        shipping.get("price")
                    )

                    if delivery == 0:
                        delivery = None

            discount = 0

            if (
                price is not None
                and ref
                and price < ref
            ):
                discount = 100 * (1 - price / ref)

            flag = bool(re.search(
                r"preisfehler|błąd cenowy|"
                r"price error|preisirrtum|"
                r"błąd walutowy",
                title, re.I
            ))

            if discount < 50 and not flag:
                continue

            candidates.append((
                flag, discount, ident, title,
                price, ref, delivery
            ))

        candidates.sort(
            key=lambda x: (x[0], x[1]),
            reverse=True
        )

        report = [
            country,
            "Rekordy: " + str(len(items)),
            "Kandydaci: " + str(len(candidates))
        ]

        for flag, discount, ident, title, price, ref, delivery in candidates[:4]:

            target = resolve(base, ident)

            report.extend([
                "",
                title[:150],
                "ID: " + ident,
                "Cena portalu: " + str(price) + " " + currency,
                "Porownawcza: " + str(ref),
                f"Rabat portalu: {discount:.1f}%",
                "Dostawa wg portalu: " + str(delivery),
                "Adres odzyskany: " + str(bool(target)),
                "Sklep: " + (
                    urlsplit(target).hostname
                    if target else "?"
                ),
                "Kontrola: " + shop_check(
                    target, price, currency
                )
            ])

            if (
                price is not None
                and delivery is not None
            ):
                total = price + delivery

                report.append(
                    f"Suma gdy dostawa osobno: {total:.2f} {currency}"
                )

                if ref and total < ref:
                    net_discount = 100 * (
                        1 - total / ref
                    )

                    report.append(
                        f"Rabat po dostawie: {net_discount:.1f}%"
                    )

            if country == "DE":
                report.append(
                    "Dostawa do PL: NIEPOTWIERDZONA"
                )

        return "\n".join(report)

    except HTTPError as e:
        return country + ": HTTP " + str(e.code)

    except Exception as e:
        return country + ": " + type(e).__name__

sources = [
    (
        "PL",
        "https://www.pepper.pl",
        "/nowe",
        "PLN"
    ),
    (
        "DE",
        "https://www.mydealz.de",
        "/new",
        "EUR"
    )
]

with ThreadPoolExecutor(max_workers=2) as pool:
    results = list(pool.map(collect, sources))

report = (
    "TEST KOLEKTORA 2.1\n"
    "Tylko diagnostyka - nie alert zakupowy\n\n"
    + "\n\n".join(results)
)

try:
    token = os.environ["BOT_TOKEN"]

    req = urllib.request.Request(
        "https://api.telegram.org/bot"
        + token + "/sendMessage",
        data=json.dumps({
            "chat_id": os.environ["CHAT_ID"],
            "text": report[:3900],
            "link_preview_options": {
                "is_disabled": True
            }
        }).encode(),
        headers={
            "Content-Type": "application/json"
        }
    )

    with urllib.request.urlopen(
        req, timeout=20
    ) as r:
        if not json.load(r).get("ok"):
            raise RuntimeError()

    print("Collection completed")

except Exception:
    print("Notification failed")
    raise SystemExit(1)
