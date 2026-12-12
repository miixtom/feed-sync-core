import datetime as dt
import unittest

from scan_status import report, SAVE

NOW = dt.datetime(2026, 12, 12, 10, 30, tzinfo=dt.timezone.utc)


def run(i, event="workflow_dispatch", **changes):
    return dict(dict(id=i, head_sha="abc", head_branch="main", event=event,
                     status="completed", conclusion="success", run_attempt=1,
                     updated_at=f"2026-12-12T10:{i*5:02}:30Z"), **changes)


def jobs(path):
    i = int(path.split("/")[2])
    names = ["Restore opaque observations", "Scheduled observation scan"]
    if i == 1:
        names.append(SAVE)
    else:
        names.append("Authenticated observations from 1-1")
    if i == 4:
        names = ["Private diagnostics"]
    steps = [dict(name=n, conclusion="success", started_at=f"2026-12-12T10:{i*5:02}:00Z")
             for n in names]
    return {"jobs": [dict(conclusion="success", steps=steps)]}


class ScanTests(unittest.TestCase):
    def test_shared_older_cache_without_resave(self):
        data = report("abc", [run(3), run(1, "schedule"), run(2)], jobs, NOW)
        self.assertEqual(data["native_schedule"]["age_minutes"], 25)
        self.assertEqual(data["dispatch_origin"], "unverified")
        observed = data["observe_dispatch"]
        self.assertEqual(observed["gaps_minutes"], [5])
        self.assertEqual(observed["age_minutes"], 15)
        self.assertEqual([s["authenticated_from"] for s in observed["scans"]], [1, 1])
        self.assertFalse(any(s["saved"] for s in observed["scans"]))

    def test_exclusions(self):
        runs = [run(1, "push"), run(2, conclusion="failure"), run(3, head_sha="old"),
                run(4), run(5, run_attempt=2), run(1, head_branch="other")]
        data = report("abc", runs, jobs, NOW)
        self.assertEqual(data["observe_dispatch"]["scans"], [])
        self.assertIsNone(data["native_schedule"]["age_minutes"])

    def test_missing_or_overlapping_writer(self):
        for runs in ([run(2)], [run(1, updated_at="2026-12-12T10:11:00Z"), run(2)]):
            data = report("abc", runs, jobs, NOW)
            self.assertIsNone(data["observe_dispatch"]["scans"][0]["authenticated_from"])
