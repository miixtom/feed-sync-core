"""Read-only evidence for the latest ten runs per trigger on main."""
import datetime as dt
import json
import re

from project_status import WORKFLOW, get_json

TRIGGERS = {"schedule": "native_schedule", "workflow_dispatch": "observe_dispatch"}
SAVE = "Persist opaque observations"


def parse_timestamp(value):
    if not isinstance(value, str):
        raise ValueError("missing timestamp")
    stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("timestamp lacks timezone")
    return stamp


def scan(run, head, fetch, now):
    if (run["event"] not in TRIGGERS or run["head_sha"] != head
            or run["head_branch"] != "main" or run["status"] != "completed"
            or run["conclusion"] != "success" or run["run_attempt"] != 1):
        return None
    jobs = fetch(f"actions/runs/{run['id']}/attempts/1/jobs")["jobs"]
    if len(jobs) != 1 or jobs[0]["conclusion"] != "success":
        return None
    steps = {s["name"]: s for s in jobs[0]["steps"] if s["conclusion"] == "success"}
    if ("Scheduled observation scan" not in steps or "Private diagnostics" in steps
            or "Restore opaque observations" not in steps):
        return None
    sources = [int(m[1]) for name in steps
               if (m := re.fullmatch(r"Authenticated observations from ([1-9][0-9]*)-1", name))]
    started = parse_timestamp(steps["Scheduled observation scan"]["started_at"])
    finished = parse_timestamp(run["updated_at"])
    ordered = ["Restore opaque observations", "Scheduled observation scan"]
    ordered += [name for name in steps if re.fullmatch(r"Authenticated observations from ([1-9][0-9]*)-1", name)]
    if SAVE in steps:
        ordered.append(SAVE)
    previous = None
    for name in ordered:
        step = steps[name]
        begin = parse_timestamp(step["started_at"])
        end = parse_timestamp(step["completed_at"])
        if not begin <= end <= finished or (previous is not None and begin < previous):
            raise ValueError("inconsistent observation step chronology")
        previous = end
    if not started <= finished <= now:
        raise ValueError("inconsistent scan chronology")
    return dict(id=run["id"], event=run["event"], saved=SAVE in steps,
                source=sources[0] if len(sources) == 1 else None,
                started=started, finished=finished,
                restore_started=parse_timestamp(steps["Restore opaque observations"]["started_at"]))


def report(head, runs, fetch, now):
    scans = {s["id"]: s for r in runs if (s := scan(r, head, fetch, now))}
    result = {"head": head, "dispatch_origin": "unverified"}
    for event, label in TRIGGERS.items():
        rows = sorted((s for s in scans.values() if s["event"] == event),
                      key=lambda s: s["started"], reverse=True)
        for row in rows:
            source = scans.get(row.pop("source"))
            restore_started = row.pop("restore_started")
            row["authenticated_from"] = (source["id"] if source and source["saved"]
                                         and source["id"] != row["id"]
                                         and source["finished"] <= restore_started else None)
        times = [s["started"] for s in rows]
        result[label] = {
            "age_minutes": round((now - times[0]).total_seconds()/60, 2) if times else None,
            "gaps_minutes": [round((a-b).total_seconds()/60, 2) for a, b in zip(times, times[1:])],
            "scans": rows,
        }
    return result


def main():
    try:
        head = get_json("branches/main")["commit"]["sha"]
        runs = [r for event in TRIGGERS for r in
                get_json(f"{WORKFLOW}/runs?branch=main&event={event}&per_page=10")["workflow_runs"]]
        result = report(head, runs, get_json, dt.datetime.now(dt.timezone.utc))
        if get_json("branches/main")["commit"]["sha"] != head:
            raise ValueError("main changed")
        print(json.dumps(result, default=str))
        return 0
    except (OSError, KeyError, TypeError, ValueError):
        print('{"status":"unknown"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
