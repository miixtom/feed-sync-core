import datetime as dt
import unittest
from project_status import assess

NOW = dt.datetime(2026, 12, 12, 9, 0, tzinfo=dt.timezone.utc)

def run(sha="current", event="push", status="completed", conclusion="success",
        created="2026-12-12T08:55:00Z", ident=1):
    return dict(head_sha=sha, event=event, status=status, conclusion=conclusion,
                created_at=created, id=ident)

class ProjectStatusTests(unittest.TestCase):
    def test_old_green_is_not_current_green(self):
        result = assess("current", [run(sha="old")], [], NOW)
        self.assertEqual(result["push_ci"], "unknown")
        self.assertEqual(result["schedule"], "unobserved")

    def test_latest_failure_overrides_older_green(self):
        result = assess("current", [run(ident=1), run(ident=2, conclusion="failure")], [], NOW)
        self.assertEqual(result["push_ci"], "failure")

    def test_pending_ci_not_green(self):
        result = assess("current", [run(status="in_progress", conclusion=None)], [], NOW)
        self.assertEqual(result["push_ci"], "pending")

    def test_push_is_not_schedule(self):
        result = assess("current", [run()], [run()], NOW)
        self.assertEqual(result["push_ci"], "success")
        self.assertEqual(result["schedule"], "unobserved")

    def test_stale_schedule(self):
        result = assess("current", [], [run(event="schedule", created="2026-12-12T08:20:00Z")], NOW)
        self.assertEqual(result["schedule"], "stale")

    def test_recent_schedule_does_not_verify_alerts_or_persistence(self):
        result = assess("current", [run()], [run(event="schedule")], NOW)
        self.assertEqual(result["schedule"], "recent_schedule_success")
        self.assertEqual(result["verified_alerts"], "unverified")
        self.assertEqual(result["state_persistence"], "unverified")

    def test_recent_old_revision_is_not_current_monitoring(self):
        result = assess("current", [run()], [run(sha="old", event="schedule")], NOW)
        self.assertEqual(result["schedule"], "recent_other_revision")
        self.assertEqual(result["schedule_head"], "old")

    def test_failed_schedule(self):
        result = assess("current", [], [run(event="schedule", conclusion="failure")], NOW)
        self.assertEqual(result["schedule"], "failed")

    def test_future_timestamp_not_fresh(self):
        result = assess("current", [], [run(event="schedule", created="2026-12-12T09:10:00Z")], NOW)
        self.assertEqual(result["schedule"], "unknown")

    def test_head_moved_during_read_is_unknown(self):
        from unittest.mock import patch
        from io import StringIO
        from project_status import main
        with patch("project_status.get_json", side_effect=[{"commit":{"sha":"a"}},
                   {"workflow_runs":[]}, {"workflow_runs":[]}, {"commit":{"sha":"b"}}]), \
             patch("sys.argv", ["project_status.py"]), patch("sys.stdout", new_callable=StringIO) as out:
            self.assertEqual(main(), 2)
            self.assertIn("evidence_unavailable_or_head_changed", out.getvalue())

    def test_network_failure_is_unknown(self):
        from unittest.mock import patch
        from io import StringIO
        from project_status import main
        with patch("project_status.get_json", side_effect=OSError), \
             patch("sys.argv", ["project_status.py"]), patch("sys.stdout", new_callable=StringIO) as out:
            self.assertEqual(main(), 2)
            self.assertIn('"status":"unknown"', out.getvalue())

    def test_schedule_intervals_newest_first_include_failed_runs(self):
        runs = [run(event="schedule", ident=1, created="2026-12-12T08:30:00Z"),
                run(event="schedule", ident=3), run(event="workflow_dispatch"),
                run(event="schedule", ident=2, conclusion="failure",
                    created="2026-12-12T08:50:00Z")]
        result = assess("current", [], runs, NOW)
        self.assertEqual(result["sampled_schedules"], 3)
        self.assertEqual(result["schedule_gaps_minutes"], [5, 20])
        self.assertEqual(result["state_persistence"], "unverified")

    def test_single_or_invalid_schedule_has_no_interval(self):
        good = run(event="schedule")
        for runs in ([good], [good, run(event="schedule", ident=2, created=None)],
                     [good, good]):
            self.assertEqual(assess("current", [], runs, NOW)["schedule_gaps_minutes"], [])

    def test_persistence_requires_exact_cache_chain(self):
        from project_status import persistence
        previous = dict(run(event="schedule", created="2026-12-12T08:50:00Z"),
                        updated_at="2026-12-12T08:51:00Z", run_attempt=1)
        current = dict(run(event="schedule", ident=2), run_attempt=1)
        pair = [current, previous]
        def jobs(name):
            return {"jobs": [{"conclusion": "success", "steps": [
                dict(name=n, conclusion="success") for n in ("Scheduled observation scan", name)]}]}
        evidence = {"actions/runs/1/attempts/1/jobs": jobs("Persist opaque observations"),
                    "actions/runs/2/attempts/1/jobs": jobs("Authenticated observations from 1-1")}
        def check(runs):
            return persistence("current", runs, evidence.__getitem__)
        self.assertEqual(check(pair), "verified_previous_scan")
        for change in (dict(run_attempt=2), dict(head_sha="old"), dict(conclusion="failure"),
                       dict(updated_at="2026-12-12T08:56:00Z")):
            self.assertEqual(check([current, dict(previous, **change)]), "unverified")
        evidence["actions/runs/2/attempts/1/jobs"] = jobs("Authenticated observations from 3-1")
        self.assertEqual(check(pair), "unverified")
