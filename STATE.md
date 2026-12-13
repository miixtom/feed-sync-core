# Project checkpoint — historical, recheck before use

## Worker build and native scan at 2026-12-12 17:18 UTC

Main a0150426bb80cc3d2d318496b5920cd0fa41aa59, push 48962937826 passed.
Native run 49000553522 started scanning at 16:56:03 UTC, authenticated
state from dispatch 48963701282 and saved state. No second native run
observed. Recheck cadence and authenticated reuse across native scans.
The root Wrangler config targets the existing scheduler. Cron triggers
remain dashboard-managed. The local Wrangler dry run and workerd tests
with mocked requests do not establish deployment or recurring scans.

## Scheduler compatibility check at 2026-12-12 16:53 UTC

Main a0150426bb80cc3d2d318496b5920cd0fa41aa59, push 48962937826 passed.
No native schedule observed. Latest dispatch 48963758211. The original
scheduler failed before its first request in local workerd 2026-12-10
with compatibility date 2025-01-01. Manual redirect handling passed
a mocked scan dispatch and rejected GET 302 and POST 307 on both
2025-01-01 and 2026-12-10 compatibility dates. Local tests passed
(54 Python and 14 JavaScript). Verify deployment separately using
scheduled invocation results and matching observation runs on main.

## Evidence at 2026-12-12T09:01:03Z

- Public main 0b9ef977a7f31097227bad0cd004f74b331b4cf7, push 48955329689.
  Regression and live smoke steps passed. Local discovery passed 51 tests.
  Previous 1ed15e7 / 48955234396 also passed both steps.
- On both new-listings pages 30 of 33 extracted threads had usable publication
  dates and the newest was within 15 minutes. After initial filters PL had 29
  priced records and 3 candidates, DE 21 and 6. These samples overlap and
  cannot establish individual candidate freshness or market-wide coverage.
- Corrected false exclusions of laptops and e-readers with six hardware and
  four digital regression examples. Independent labels for false-positive
  measurement remain unavailable. Local PL/DE access still failed.
- Active workflow, public non-fork main, zero scheduled runs. No measured gaps
  or verified cache continuity. First scheduled run remains an external dependency.

## Earlier evidence at 2026-12-12T08:56:17Z

- Public main: 804dfb4dd52f321cdf48a44e99c3d4e45b9876b4. Push 48954913538
  passed regression and live PL/DE smoke steps. Local discovery passed 48 tests.
  Earlier push runs aa13ff8 / 48954611314, 7a374d0 / 48954740281 and
  101244d / 48954844720 also passed both steps.
- Workflow active, default branch main, schedule 3-58/5 UTC. Repository and
  workflow API queries returned zero schedule events. No gaps measurable.
  GitHub documents possible delays and dropped jobs under load. Cause unknown.
  See https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
- Two local synthetic scans demonstrated authenticated reuse without printing
  offer data. Scheduled persistence remains UNVERIFIED. Local proxy denied
  PL/DE access (403). Live evidence above comes from GitHub Actions only.
- Same-currency and FX-adjusted purchase and shipping boundaries tested.
  Synthetic status conflicts accepted fell from 5 to 0 with one active control
  retained. At 08:56:26Z, 10 synthetic duplicate conflicts in both input orders
  yielded 5 candidates on 101244d and 0 on 804dfb4. Real false-positive rate unknown.
- README documents coverage and Amazon limitations. No independent market price,
  verified variant/pack and delivery to PL combination established. Listing
  freshness and direct Amazon access remain unverified. Diagnostics only.

## Next action

Read actual main, push jobs and scheduled history again. Keep the revision
stable for two successful schedule events. Inspect the cache link and creation
gaps using project_status.py. If still absent, investigate scheduler availability
with the repository administrator. Do not substitute dispatch for schedule.
Obtain permitted independent comparable product and delivery evidence before
evaluating real precision or enabling alerts. Do not publish raw records.

## Offline comparison candidate — 2026-12-13

Based on f31cc95507a695e5a49e2242a9e61a739bfedb45. A local isolated
comparison reproduced 18 false signals from six missing-value labels across
three fields on a239d98. The replacement accepts canonical ASCII catalog
identifiers and explicit condition codes, rejects known placeholders, and
retains exact matching. All 10 module tests passed, including 49 additional
subcases. Full regression and exact-revision CI remain unverified. No source
adapter, notifications or scheduler changes are included. Adapter identity
verification is still required; an opaque syntactically valid code alone is
not proof of a match. Independent review is required before integration.

## Catalog evidence gate — 2026-12-13

Require an exact entry in a separately established immutable catalog, in
addition to both offer attestations. No catalog evidence means no signal.
Local module suite 13/13. Fixed-seed synthetic comparison: 1000 unregistered
tokens rejected, 200/200 valid candidate signals preserved, and 600/600
ordinary discount, mismatch and unverified cases correctly not flagged.
Previous revisions flagged all 1000 unregistered tokens. An empty catalog
suppresses all candidates; a deliberately contaminated catalog still admitted
100/100 false signals. The trust boundary is the upstream evidence provider;
no real-source accuracy or independent review is established. No deployment.
