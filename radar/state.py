import json
import os
from datetime import date, timedelta
from pathlib import Path

KEEP_DAYS = 120


def load(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def save(path: Path, seen: dict[str, str]) -> None:
    cutoff = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    seen = {k: v for k, v in seen.items() if v >= cutoff}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(seen, indent=0, sort_keys=True))
    os.replace(tmp, path)  # a crash mid-write can't leave a half-written state file
