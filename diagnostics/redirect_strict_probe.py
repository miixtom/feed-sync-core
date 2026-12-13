"""Strict redirect evidence experiment: no merchant requests, aggregate logs."""
from collections import Counter
import json
import re
from urllib.parse import urljoin, urlsplit, parse_qs

from collector import (SOURCES, PORTALS, REDIRECTS, SHOPS, collect_safe,
                       safe, request, direct_product)


def trace_strict(base, ident, denied, fetch=request):
    if not isinstance(ident, str) or not re.fullmatch(r"[0-9]{1,15}", ident):
        return "invalid_id"
    if not safe(base, PORTALS):
        return "invalid_portal"
    url = base + "/visit/threadmain/" + ident
    seen = set()
    for _ in range(4):
        if not safe(url, PORTALS):
            return "external_destination"
        if url in seen:
            return "redirect_loop"
        seen.add(url)
        host = urlsplit(url).hostname
        if host in denied:
            return "blocked_this_run"
        try:
            status, location, _ = fetch(url, PORTALS, retries=0)
        except Exception:
            return "request_error"
        if status in {401, 403, 429}:
            denied.add(host)
            return "access_denied"
        if status not in REDIRECTS:
            return "non_redirect_200" if status == 200 else "non_redirect_http_error"
        if not location:
            return "missing_location"
        if len(location) > 16384:
            return "oversized_location"
        try:
            target = urljoin(url, location)
            if not safe(target):
                return "unsafe_destination"
            query = parse_qs(urlsplit(target).query, max_num_fields=100)
            hints = {p for group in query.values() for v in group
                     if (p := direct_product(v))}
            product = direct_product(target)
        except (ValueError, TypeError):
            return "malformed_location"
        if product:
            if hints - {product}:
                return "conflicting_product_hint"
            return "direct_redirect_product"
        if safe(target, PORTALS):
            # A product-looking query value is not proof of the next hop.
            url = target
            continue
        if hints:
            return "unverified_embedded_hint"
        return ("known_shop_unrecognized_path" if safe(target, SHOPS)
                else "other_external_destination")
    return "redirect_limit"


def main():
    healthy = 0
    denied = set()
    for source in SOURCES:
        result = collect_safe(source)
        country = source[0]
        if not result["ok"]:
            print(json.dumps({"country": country, "source_ok": False}))
            continue
        healthy += 1
        counts = Counter(trace_strict(result["base"], item["id"], denied)
                         for item in result["candidates"][:5])
        print(json.dumps({"country": country, "source_ok": True,
                          "sampled": sum(counts.values()), "strict_outcomes": dict(counts)},
                         sort_keys=True))
    if healthy != len(SOURCES):
        raise SystemExit("One or more portal sources unavailable")


if __name__ == "__main__":
    main()
