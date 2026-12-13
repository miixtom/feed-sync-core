"""Bounded live portal evidence audit. No merchant requests or raw offer logs."""
from collections import Counter
import json
from urllib.parse import urlsplit
from collector import SOURCES, collect_safe, resolve

def main():
    healthy = 0
    for source in SOURCES:
        result = collect_safe(source)
        country = source[0]
        if not result["ok"]:
            print(json.dumps({"country": country, "source_ok": False}))
            continue
        healthy += 1
        sample = result["candidates"][:5]
        counts = Counter()
        for item in sample:
            counts["sampled"] += 1
            counts["portal_reference_present"] += int(item["ref"] is not None and item["ref"] > 0)
            counts["portal_shipping_present"] += int(item["shipping"] is not None)
            try:
                url, _ = resolve(result["base"], item["id"])
            except Exception:
                counts["resolution_error"] += 1
                continue
            if not url:
                counts["unresolved"] += 1
                continue
            counts["direct_product_link"] += 1
            host = urlsplit(url).hostname
            if host in {"www.amazon.pl", "www.amazon.de"}:
                counts["amazon_asin_in_link"] += 1
            else:
                counts["other_recognized_shop"] += 1
        print(json.dumps({"country": country, "source_ok": True,
            "records": result["records"], "candidates": len(result["candidates"]),
            "publication": result["publication"], "coverage": dict(counts),
            "merchant_price_verified": 0, "independent_identity_verified": 0,
            "delivery_to_poland_verified": 0, "purchase_ready": 0}, sort_keys=True))
    if healthy != len(SOURCES):
        raise SystemExit("One or more portal sources unavailable")

if __name__ == "__main__":
    main()
