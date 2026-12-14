# feed-sync-core
## Scope of evidence

Run `python3 -m unittest discover -q` and `python3 collector.py --scan-only`.
The scan checks one new-listings page per country (Pepper PL and mydealz DE).
Empty extraction or no titled positive-price records fails the check. A successful
scan with zero candidates only describes those pages. Neither the age of listings
nor wider market coverage is established by HTTP success.

The push smoke test reports the newest explicit portal publication age in
15-minute and one-hour bands. The dated fraction covers unique extracted
threads with usable publication times, excluding ambiguous records from the
numerator. Missing, future, conflicting and timezone-naive timestamps cannot
establish freshness. A recent publication need not be a candidate. The priced
count follows activity, locality and content filters and precedes discount
selection. Candidate counts do not measure verified deals or precision.

Amazon PL/DE are possible destinations of portal links. No direct Amazon feed,
API entitlement or permission for bulk collection has been established. No direct
Amazon discovery is enabled. Only use permitted public pages. Stop on access
denial, throttling or challenge pages. Never bypass these controls.
For Amazon diagnostics a price/stock signal requires a single structured product
and offer, the linked ASIN, matching currency, availability and a price within
the diagnostic tolerance. It cannot establish the pack advertised by the portal,
a comparable independent market price, or actual delivery to Poland.

The purchase and shipping limits in `landed_cost.py` require supplied costs.
Foreign limits take EUR product and shipping amounts and a PLN reference and
fixed costs. Missing delivery is unknown. A hypothetical budget does not prove
that a seller ships to Poland. No purchase alerts are enabled.

Run `python3 project_status.py` for current GitHub evidence. Gaps are minutes
between creation times of the last ten scheduled runs, newest first, including
failures. A zero exit code checks push CI and one recent schedule success only.
For persistence, the latest two schedules must succeed on the same current
revision, without retries or overlap. The earlier must save and the later must
authenticate nonempty state from that exact cache. Unchanged state may skip
saving, leaving this conservative check unverified.

## Optional independent scheduling fallback
Native GitHub cron stays enabled. If it does not produce runs, an independent scheduler may invoke the workflow with `ref: main`, `mode: observe`. This is a scan-only workflow_dispatch, not a native schedule and not a verified purchase alert. The default manual mode is now observe; private diagnostics require explicitly selecting private-diagnostics. Both observation paths share a concurrency group and the same authenticated cache. The existing project_status.py reports native schedule evidence only; external recurring execution must be verified separately through the scheduler's own execution records and actual GitHub observation steps, including the authenticated cache link. See scheduler/worker.mjs and its synthetic tests. Never embed a token in code, logs, or the public repository. Do not deploy a paid scheduler. The optional Worker needs an independently configured secret scoped to this public repository; its HTTP handler returns 404. See PRIVACY.md. No external scheduler is activated by committing this code.

Run `python3 scan_status.py` for separate schedule and observe dispatch evidence.
It samples ten runs per trigger on main and measures successful first-attempt
scan step starts on the current SHA, newest first. Gaps omit failed scans.
A non-null authenticated_from links a restore to a successful earlier writer
in either sample. Unchanged scans may reuse the same writer. Missing links
(including writers outside the sample) remain unverified. Exit 0 means the
query completed. Dispatch timing cannot identify the external caller.
