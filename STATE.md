# Current state — overwrite on change, recheck before use

Detailed evidence lives in pull requests and in [docs/history](docs/history/STATE-2026-12.md).

## 2026-12-16

- Main runs the collector (Pepper PL `/nowe`, mydealz DE `/new`) through the
  Cloudflare scheduler and `workflow_dispatch`, about every five minutes.
  Native `schedule` events remain rare (3 since 2026-12-12) and are not relied on.
- This revision integrates two independently reviewed offline modules:
  `scan_status.py` (native vs dispatched scan evidence, cache reuse) and
  `price_anomaly.py` (possible EUR/PLN mix-ups on pre-matched PL/DE offers).
  Neither has a data feed or a notification path.
- Each scan prints `Signals <country> ...`: aggregate counts of usable listings
  in a possible EUR-as-PLN price band (PL), with currency-error words,
  multi-buy offers, returns/open-box offers, German product titles on the
  Polish portal, and merchant fields. Counts only, no identifiers; a week of
  counts showed (16 Dec, 103 scans): merchant field on ~84% of listings, no German
  titles on the Polish portal, PL currency-band hits mostly on Amazon listings.
- Observation scans send lead notifications to the owner's Telegram (`--notify-leads`):
  currency-error words, currency band + Amazon merchant, multi-buy, returns.
  Each lead once (opaque state), at most 5 per hour; logs show counts only.
- Local checks for this revision: 100 Python, 15 scheduler and 6 userscript JavaScript tests, offline.
- Not established: a permitted independent price source, verified variant and
  pack identity, delivery cost to Poland, real false-positive rate.
  Purchase alerts stay disabled.

## Next action

Obtain permitted, comparable product and delivery evidence before evaluating
precision or enabling alerts. Keep raw records and secrets out of the repository.
