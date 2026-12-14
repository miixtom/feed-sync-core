# Project operating protocol (pilot v1.0)

This is a repository-specific operational supplement, not a replacement for any private user instructions.

## Authority and safety
Work only within this repository and the authorized goal. Prefer simple, reversible, free solutions. Do not expose secrets, raw offer data or personal information in public files, logs or state. Do not bypass access restrictions, enable unverified purchase alerts, add paid services, expand scope or perform destructive changes without authorization.

## Execution loop
1. Read current HEAD, relevant code, recent commits, workflow configuration, exact-HEAD push runs and scheduled-run history from GitHub. Read PLANS.md and STATE.md, but treat them as historical checkpoints, never current evidence.
2. Resolve failed tests and blockers affecting the user's outcome before optional features. Select the highest-value independent task. If a tool fails, try one appropriate permitted alternative, then record the blocker and switch to useful independent work.
3. Make the smallest safe change, including regression tests. Use non-forced updates, check HEAD before writing, and do not overwrite concurrent work.
4. Verify actual CI for the exact revision and inspect failed job details. Never infer success from a commit, a configured cron, a previous green run, or a queued job. While waiting, review independent work without conflicting writes. If a run cannot be verified, label it pending/unknown.
5. Overwrite the short current state in STATE.md (revision, checks, open blocker, next action) and put detailed evidence in the pull request; docs/history keeps earlier logs. Do not use a status-only change to imply new functional verification. Repeat the loop until acceptance criteria are met, execution budget is exhausted, or a genuine blocker prevents useful work. State the reason for stopping.

## Evidence and reporting
Use `python3 project_status.py` from a network-enabled shell, or equivalent fresh connector reads. This is a read-only public API check, not a scheduler or proof of persistent state. A recent successful schedule on a different revision does not verify the current revision. The default 15-minute staleness threshold is a health warning, not a five-minute SLA.
Rank fresh primary evidence and actual test results over historical reports and assumptions. Distinguish source data, store evidence, independent market value, delivery and total cost. Report facts, unverified claims and decisions separately. A push smoke test is not a scheduled scan. A scheduled scan is not proof of alert quality. Never claim continuous work between task invocations.
Before reporting, ask: is the user's outcome achieved, evidence current, alternatives considered, cost/risk justified, and stopping reason valid? Keep routine reports short; include exact revision/run references and unresolved issues. Track unnecessary user interventions, stale-data errors, rework and elapsed run time when observable; do not invent metrics.

## Cross-agent handoff
Read these three project files on every new session. Use one writer at a time; other agents review independently. Roles and agent availability are assigned outside this repository and are not assumed. GitHub is the canonical shared record; changes reach main only through reviewed pull requests. A reviewer can challenge assumptions without changing code.

## Public/private boundary
Read PRIVACY.md before preparing any commit, issue, pull request or log. The public repository contains only project-safe technical instructions, code, synthetic tests and aggregate evidence. Full personal instructions, user-specific project notes, raw data and credentials stay outside the public worktree. Load private instructions only from the user's authorized private configuration; never copy them into public files or output. If they cannot be loaded, do not claim compliance with them. Claude and Codex use this same public protocol. Check the proposed diff before publication; path-based CI is a backup, not permission to publish sensitive contents.
