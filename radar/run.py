"""Daily run: fetch, dedupe against what we've seen, score, find contacts, draft, digest.

    python -m radar.run                 normal run
    python -m radar.run --dry-run       don't update state or send the digest
    python -m radar.run --no-llm        keyword scoring only, no drafts

Every run writes runs/YYYY-MM-DD/summary.json. Exit code is 1 if any stage
had a problem, so systemd (or cron + the health check) can alert on it.
"""
import argparse
import json
import logging
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import contacts, digest, drafts, score, sources, state
from .http import session

log = logging.getLogger("radar")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--icp", default="icp.json")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-llm", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    data = Path(args.data_dir)
    run_dir = data / "runs" / date.today().isoformat()
    run_dir.mkdir(parents=True, exist_ok=True)
    icp = json.loads(Path(args.icp).read_text())
    http = session()
    errors: list[str] = []
    summary = {
        "date": date.today().isoformat(),
        "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": {}, "errors": errors,
    }

    fetched = []
    for name, fetch, days in sources.SOURCES:
        try:
            items = fetch(http, sources.since_days(days))
            summary["sources"][name] = len(items)
            fetched.extend(items)
            log.info("%s: %d", name, len(items))
        except Exception as exc:
            summary["sources"][name] = None
            errors.append(f"source {name} failed: {exc}")
            log.error("%s failed: %s", name, exc)

    seen_path = data / "seen.json"
    seen = state.load(seen_path)
    signals = [s for s in sources.dedupe(fetched) if s["id"] not in seen]
    (run_dir / "signals.json").write_text(json.dumps(signals, indent=2))
    log.info("%d fetched, %d new", len(fetched), len(signals))

    scored, score_errors = score.score(signals, icp, use_llm=not args.no_llm)
    errors.extend(f"scoring: {e}" for e in score_errors)
    (run_dir / "scored.json").write_text(json.dumps(scored, indent=2))

    written = []
    if not args.no_llm:
        leads = [s for s in scored if s["fit"] in ("high", "medium") and s["company"]]
        for lead in leads[: icp.get("draft_limit", 5)]:
            try:
                people = contacts.find(http, lead["company"], icp["personas"])
            except contacts.ContactError as exc:
                errors.append(f"contacts: {exc}")
                people = []
            for person in people or [None]:
                try:
                    written.append(drafts.write(lead, person, icp))
                except Exception as exc:
                    errors.append(f"draft for {lead['company']}: {exc}")
    (run_dir / "drafts.md").write_text(drafts.to_markdown(written))

    ok_sources = sum(1 for v in summary["sources"].values() if v is not None)
    summary["counts"] = {
        "sources": len(sources.SOURCES), "sources_ok": ok_sources, "fetched": len(fetched),
        "new": len(signals), "high": sum(s["fit"] == "high" for s in scored),
        "scored_by_rules": sum(s["scored_by"] == "rules" for s in scored), "drafts": len(written),
    }
    page = digest.render(scored, summary)
    (run_dir / "digest.html").write_text(page)

    if not args.dry_run:
        try:
            summary["digest_sent"] = digest.send(f"Food signals {summary['date']}: {summary['counts']['high']} worth a call", page)
        except Exception as exc:
            errors.append(f"digest email: {exc}")
        # Only mark things seen once they've made it into a digest.
        today = date.today().isoformat()
        seen.update({s["id"]: today for s in signals})
        state.save(seen_path, seen)

    summary["finished"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    summary["ok"] = not errors and ok_sources > 0
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    (data / "last_run.json").write_text(json.dumps(summary, indent=2))
    log.info("done: %s", summary["counts"])
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
