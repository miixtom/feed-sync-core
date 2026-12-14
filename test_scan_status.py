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
    steps = [dict(name=n, conclusion="success", started_at=f"2026-12-12T10:{i*5:02}:00Z", completed_at=f"2026-12-12T10:{i*5:02}:00Z")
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

    def test_writer_must_finish_by_restore_start(self):
        def early_restore(path):
            data = jobs(path)
            if path == "actions/runs/1/attempts/1/jobs":
                data["jobs"][0]["steps"][-1].update(
                    started_at=stamp, completed_at=stamp)
            else:
                data["jobs"][0]["steps"][0].update(
                    started_at="2026-12-12T10:05:29Z", completed_at="2026-12-12T10:05:30Z")
            return data

        for finish, expected in (("29", 1), ("30", None), ("31", None)):
            stamp = f"2026-12-12T10:05:{finish}Z"
            writer = run(1, updated_at=stamp)
            with self.subTest(finish=finish):
                data = report("abc", [writer, run(2)], early_restore, NOW)
                reader = data["observe_dispatch"]["scans"][0]
                self.assertEqual(reader["authenticated_from"], expected)

    def test_future_and_reversed_chronology_fail_closed(self):
        cases = ([run(7)], [run(1, updated_at="2026-12-12T10:00:00Z"), run(2)],
                 [run(6)], [run(1, updated_at="2026-12-12T10:05:30")])
        for runs in cases:
            with self.subTest(runs=runs), self.assertRaises(ValueError):
                report("abc", runs, jobs, NOW)

    def test_missing_or_naive_scan_start_fails_closed(self):
        for bad in (None, "2026-12-12T10:05:00", "not-a-date"):
            def invalid_jobs(path):
                data = jobs(path)
                data["jobs"][0]["steps"][1]["started_at"] = bad
                return data
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                report("abc", [run(1)], invalid_jobs, NOW)

    def test_main_reports_unknown_for_null_start(self):
        from io import StringIO
        from unittest.mock import patch
        from scan_status import main
        data = jobs("actions/runs/1/attempts/1/jobs")
        data["jobs"][0]["steps"][1]["started_at"] = None
        responses = [{"commit": {"sha": "abc"}}, {"workflow_runs": [run(1, "schedule")]},
                     {"workflow_runs": []}, data]
        with patch("scan_status.get_json", side_effect=responses), patch("sys.stdout", new_callable=StringIO) as out:
            self.assertEqual(main(), 2)
            self.assertEqual(out.getvalue().strip(), '{"status":"unknown"}')

    def test_authentication_before_scan_end_rejected(self):
        def invalid_jobs(path):
            data = jobs(path)
            data["jobs"][0]["steps"][1]["completed_at"] = "2026-12-12T10:10:15Z"
            return data
        with self.assertRaises(ValueError):
            report("abc", [run(2)], invalid_jobs, NOW)
