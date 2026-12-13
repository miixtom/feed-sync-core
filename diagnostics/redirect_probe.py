"""Bounded redirect diagnostics. Only portal requests; no merchant requests."""
from collections import Counter
import json
import re
from urllib.parse import urljoin, urlsplit, parse_qs

from collector import (SOURCES, PORTALS, REDIRECTS, SHOPS, collect_safe,
                       safe, request, direct_product)

DENIALS = {401, 403, 429}


def trace(base, ident, denied, fetch=request):
    """Classify a portal's redirect without contacting the destination shop."""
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
        if status in DENIALS:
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
            query = parse_qs(urlsplit(target).query, max_num_fields=100)
            values = [target] + [v for group in query.values() for v in group]
            direct = {p for value in values if (p := direct_product(value))}
        except (ValueError, TypeError):
            return "malformed_location"
        if len(direct) > 1:
            return "ambiguous_product_links"
        if direct:
            return "recognized_product_link"
        if not safe(target):
            return "unsafe_destination"
        if not safe(target, PORTALS):
            return ("known_shop_unrecognized_path" if safe(target, SHOPS)
                    else "other_external_destination")
        url = target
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
        counts = Counter(trace(result["base"], item["id"], denied)
                         for item in result["candidates"][:5])
        print(json.dumps({"country": country, "source_ok": True,
                          "sampled": sum(counts.values()), "outcomes": dict(counts)},
                         sort_keys=True))
    if healthy != len(SOURCES):
        raise SystemExit("One or more portal sources unavailable")


if __name__ == "__main__":
    main()
