"""Read-only, public GitHub evidence check. Never prints offer data or secrets."""
import argparse
import datetime as dt
import json
import urllib.request

BASE = "https://api.github.com/repos/miixtom/feed-sync-core/"
WORKFLOW = "actions/workflows/connection-check.yml"

def assess(head, push_runs, scheduled_runs, now, max_gap_minutes=15):
    exact = [r for r in push_runs if r.get("head_sha") == head and r.get("event") == "push"]
    latest = max(exact, key=lambda r: (r.get("created_at", ""), r.get("id", 0)), default=None)
    ci = "unknown" if latest is None else (
        latest.get("conclusion") or "pending" if latest.get("status") == "completed" else "pending")
    schedules = [r for r in scheduled_runs if r.get("event") == "schedule"]
    schedules.sort(key=lambda r: (r.get("created_at") or "", r.get("id", 0)), reverse=True)
    recent = schedules[0] if schedules else None
    gaps = []
    for newer, older in zip(schedules, schedules[1:]):
        try:
            end, start = (dt.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
                          for r in (newer, older))
            if start <= end <= now and newer["id"] != older["id"]:
                gaps.append(round((end - start).total_seconds() / 60, 2))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    monitor = "unobserved"
    age = None
    if recent:
        monitor = "unknown"
        try:
            stamp = dt.datetime.fromisoformat(recent["created_at"].replace("Z", "+00:00"))
            age = (now - stamp).total_seconds() / 60
            if age < 0:
                monitor = "unknown"
            elif age > max_gap_minutes:
                monitor = "stale"
            elif recent.get("status") != "completed":
                monitor = "pending"
            elif recent.get("conclusion") != "success":
                monitor = "failed"
            elif recent.get("head_sha") != head:
                monitor = "recent_other_revision"
            else:
                monitor = "recent_schedule_success"
        except (AttributeError, KeyError, TypeError, ValueError):
            pass
    return {"head": head, "push_ci": ci, "push_run": latest.get("id") if latest else None,
            "sampled_schedules": len(schedules), "schedule_gaps_minutes": gaps,
            "schedule": monitor, "schedule_run": recent.get("id") if recent else None,
            "schedule_head": recent.get("head_sha") if recent else None,
            "schedule_age_minutes": round(age, 1) if age is not None else None,
            "state_persistence": "unverified", "verified_alerts": "unverified"}

def persistence(head, runs, fetch):
    """Require consecutive successful scans and an authenticated cache link."""
    schedules = sorted((r for r in runs if r.get("event") == "schedule"),
                       key=lambda r: (r["created_at"], r["id"]), reverse=True)
    if len(schedules) < 2:
        return "unverified"
    current, previous = schedules[:2]
    if any(r["head_sha"] != head or r["status"] != "completed" or
           r["conclusion"] != "success" or r.get("run_attempt") != 1
           for r in (current, previous)):
        return "unverified"
    if previous["id"] == current["id"] or previous["updated_at"] > current["created_at"]:
        return "unverified"
    for run, required in ((previous, "Persist opaque observations"),
                          (current, f"Authenticated observations from {previous['id']}-1")):
        jobs = fetch(f"actions/runs/{run['id']}/attempts/1/jobs")["jobs"]
        if len(jobs) != 1 or jobs[0]["conclusion"] != "success":
            return "unverified"
        passed = {s["name"] for s in jobs[0]["steps"] if s["conclusion"] == "success"}
        if not {"Scheduled observation scan", required} <= passed:
            return "unverified"
    return "verified_previous_scan"


def get_json(path):
    req = urllib.request.Request(BASE + path, headers={"Accept": "application/vnd.github+json",
                                                       "User-Agent": "feed-sync-core-status"})
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.load(response)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        head = get_json("branches/main")["commit"]["sha"]
        push = get_json(WORKFLOW + "/runs?event=push&head_sha=" + head + "&per_page=10")
        sched = get_json(WORKFLOW + "/runs?event=schedule&per_page=10")
        # Reject a mixed snapshot if main moved during reads.
        if get_json("branches/main")["commit"]["sha"] != head:
            raise ValueError("HEAD moved")
        result = assess(head, push["workflow_runs"], sched["workflow_runs"],
                        dt.datetime.now(dt.timezone.utc))
        if result["schedule"] == "recent_schedule_success":
            try:
                result["state_persistence"] = persistence(head, sched["workflow_runs"], get_json)
            except (OSError, KeyError, TypeError, ValueError):
                pass
            if get_json("branches/main")["commit"]["sha"] != head:
                raise ValueError("HEAD moved")
        print(json.dumps(result, sort_keys=True))
        return 0 if result["push_ci"] == "success" and result["schedule"] == "recent_schedule_success" else 1
    except Exception:
        print('{"status":"unknown","reason":"evidence_unavailable_or_head_changed"}')
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
