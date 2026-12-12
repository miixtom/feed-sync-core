# Outcome and acceptance criteria

## Priority 0 — reliable collection
- [ ] Verify actual recurring schedule runs (not push/dispatch); measure observed gaps. Five-minute cron is a target, not a guarantee.
- [ ] Verify opaque state survives at least two consecutive successful scheduled scans without exposing raw offer data or secrets.
- [ ] Keep regression suite and live source smoke test green for the relevant revision.

## Priority 1 — trustworthy deal verification
- [ ] Verify exact, active product and variant, comparable independent market value, and total cost including delivery to Poland for foreign stores. Do not send unverified leads as purchase alerts.
- [ ] Document permitted Amazon source availability; do not bypass blocks or use paid APIs.
- [x] Verify maximum shipping and maximum purchase-price calculations; hypothetical costs are never delivery evidence.

## Priority 2 — higher user value
- [ ] Improve cross-listing deduplication / variant or pack-size matching only when supported by reliable evidence.
- [ ] Review source freshness and coverage; distinguish no deals from source failure.
- [ ] Measure reduced false positives, not commits or version numbers.

## Completion
A goal can be closed only when its acceptance evidence is fresh and recorded, or the remaining blocker and partial outcome are explicitly documented. A session ending is not goal completion.

## Goal handoff (Codex or another execution environment)
Complete the highest-priority feasible items using AGENTS.md. Start with current GitHub HEAD and Actions evidence, not the last report. Make tested, reversible changes in this repository only. Preserve privacy and free-operation constraints. Continue through successive independent tasks while the environment allows. Stop only for achieved criteria, explicit time/budget limit, or a documented blocker with no useful permitted alternative. Record exact evidence and next action in STATE.md. No paid services, unverified alerts, or access-control bypasses.
