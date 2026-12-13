"""Alert if the last run failed or hasn't happened. Meant for a separate timer.

    python -m radar.health --max-age-hours 26

A daily job that stops running produces no error to catch, so something other
than the job itself has to notice. Posts to ALERT_URL (an ntfy topic, Slack
webhook or anything that takes a plain POST body) and exits 1.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests


def problems(last_run: Path, max_age_hours: float) -> list[str]:
    if not last_run.exists():
        return ["no run has been recorded yet"]
    s = json.loads(last_run.read_text())
    found = []
    age = datetime.now(timezone.utc) - datetime.fromisoformat(s["finished"])
    if age.total_seconds() > max_age_hours * 3600:
        found.append(f"last run finished {age.total_seconds() / 3600:.0f}h ago")
    if not s.get("ok"):
        found.extend(s.get("errors") or ["last run did not finish cleanly"])
    counts = s.get("counts", {})
    if counts.get("sources_ok", 0) < counts.get("sources", 0):
        found.append(f"{counts['sources'] - counts['sources_ok']} source(s) failed")
    return found


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--max-age-hours", type=float, default=26)
    args = ap.parse_args(argv)
    found = problems(Path(args.data_dir) / "last_run.json", args.max_age_hours)
    if not found:
        print("ok")
        return 0
    message = "food-signal-radar: " + "; ".join(dict.fromkeys(found))[:900]
    print(message, file=sys.stderr)
    if os.environ.get("ALERT_URL"):
        requests.post(os.environ["ALERT_URL"], data=message.encode(), timeout=15)
    return 1


if __name__ == "__main__":
    sys.exit(main())
