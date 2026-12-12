"""Opaque, authenticated notification memory. Never persist URLs, titles, prices or secrets."""
import hashlib
import hmac
import json
import math
import time
from pathlib import Path

TTL_DAYS = 7

def digest(key, value):
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()

def offer_key(key, source, ident):
    return digest(key, "offer:" + source + ":" + str(ident))

def price_band(price):
    if price is None or price <= 0 or not math.isfinite(price):
        return None
    return max(-200, min(200, math.floor(math.log(price) / math.log(1.1))))

def price_tag(key, ident, band):
    return digest(key, "band:" + ident + ":" + str(band))

def day_now():
    return int(time.time() // 86400)

class Memory:
    def __init__(self, path, key, day=None):
        if not isinstance(key, bytes) or len(key) < 16:
            raise ValueError("Invalid state authentication key")
        self.path = Path(path)
        self.key = key
        self.day = day_now() if day is None else day
        self.entries = {}
        if self.path.is_file():
            if self.path.stat().st_size > 2_000_000:
                raise ValueError("State too large")
            data = json.loads(self.path.read_text(encoding="utf-8"))
            payload = data["payload"]
            signature = digest(self.key, payload)
            if not hmac.compare_digest(signature, data["mac"]):
                raise ValueError("State authentication failed")
            entries = json.loads(payload)
            for ident, record in entries.items():
                if self.day - TTL_DAYS < record["day"] <= self.day:
                    self.entries[ident] = record

    def eligible(self, source, ident, price):
        ident = offer_key(self.key, source, ident)
        last = self.entries.get(ident)
        if last is None:
            return True
        band = price_band(price)
        if band is None:
            return False
        # Two lower bands imply a conservative, meaningful decrease (~9% or more).
        return any(hmac.compare_digest(last["band"], price_tag(self.key, ident, old))
                   for old in range(band + 2, 201))

    def mark_sent(self, source, ident, price):
        ident = offer_key(self.key, source, ident)
        self.entries[ident] = {"day": self.day,
                               "band": price_tag(self.key, ident, price_band(price))}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.entries, sort_keys=True, separators=(",", ":"))
        data = {"payload": payload, "mac": digest(self.key, payload)}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        tmp.replace(self.path)

    def observe(self, source, ident, price):
        """For a separate observation store, retain the first/last significant low."""
        if price_band(price) is None:
            return "unknown"
        opaque = offer_key(self.key, source, ident)
        if opaque not in self.entries:
            self.mark_sent(source, ident, price)
            return "new"
        if self.eligible(source, ident, price):
            self.mark_sent(source, ident, price)
            return "lower_band"
        self.entries[opaque]["day"] = self.day
        return "unchanged"
