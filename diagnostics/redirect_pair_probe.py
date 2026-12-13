"""Paired live comparison; legacy resolver replays strict resolver's responses.

Only the strict resolver makes portal requests. No merchant requests, no raw
offer data in logs or persistent storage. An incomplete replay is unknown.
"""
from collections import Counter
import json
from unittest.mock import patch

from collector import SOURCES, collect_safe, request, resolve
from redirect_strict_probe import trace_strict


class MissingReplay(Exception):
    pass


def compare_pair(base, ident, denied, fetch=request):
    responses = {}

    def record(url, allowed, retries=0):
        response = fetch(url, allowed, retries=retries)
        # Discard response bodies; redirect evaluation never uses them.
        status, location, _ = response
        result = (status, location, "")
        responses[url] = result
        return result

    strict = trace_strict(base, ident, denied, record)

    def replay(url, allowed, retries=0):
        if url not in responses:
            raise MissingReplay()
        return responses[url]

    try:
        with patch("collector.request", side_effect=replay):
            legacy = "recognized" if resolve(base, ident)[0] else "unresolved"
    except MissingReplay:
        legacy = "incomplete_replay"
    except Exception:
        legacy = "legacy_error"
    return legacy, strict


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
        counts = Counter()
        for item in result["candidates"][:5]:
            legacy, strict = compare_pair(result["base"], item["id"], denied)
            counts[legacy + " -> " + strict] += 1
        print(json.dumps({"country": country, "source_ok": True,
                          "sampled": sum(counts.values()), "paired_outcomes": dict(counts)},
                         sort_keys=True))
    if healthy != len(SOURCES):
        raise SystemExit("One or more portal sources unavailable")


if __name__ == "__main__":
    main()
