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

    def test_failed_schedule(self):
        result = assess("current", [], [run(event="schedule", conclusion="failure")], NOW)
        self.assertEqual(result["schedule"], "failed")

    def test_future_timestamp_not_fresh(self):
        result = assess("current", [], [run(event="schedule", created="2026-12-12T09:10:00Z")], NOW)
        self.assertEqual(result["schedule"], "unknown")
