import json
from datetime import datetime, timedelta, timezone

from radar import health


def write(tmp_path, **kw):
    s = {"finished": datetime.now(timezone.utc).isoformat(), "ok": True, "errors": [],
         "counts": {"sources": 6, "sources_ok": 6}, **kw}
    p = tmp_path / "last_run.json"
    p.write_text(json.dumps(s))
    return p


def test_healthy_run(tmp_path):
    assert health.problems(write(tmp_path), 26) == []


def test_stale_run(tmp_path):
    old = (datetime.now(timezone.utc) - timedelta(hours=50)).isoformat()
    assert "50h ago" in health.problems(write(tmp_path, finished=old), 26)[0]


def test_failed_source_is_reported_even_if_run_ok(tmp_path):
    p = write(tmp_path, counts={"sources": 6, "sources_ok": 5})
    assert health.problems(p, 26) == ["1 source(s) failed"]


def test_no_run_yet(tmp_path):
    assert health.problems(tmp_path / "missing.json", 26) == ["no run has been recorded yet"]
