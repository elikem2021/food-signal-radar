# food-signal-radar

Every morning this pulls food recalls, FDA warning letter coverage, trade news and leadership hires from public sources. It throws out what it has already seen and scores the rest against an ideal customer profile. For the best leads it finds a likely champion and buyer, writes a first-touch email for a person to review, and sends one digest.

I built the first version in May 2026, when I was the North American business development manager at a food compliance software company. I had a territory and no inherited book of accounts. The question I needed answered every morning was which food companies had just had a problem my product would have caught, and who there owned it. Recalls, warning letters and new heads of food safety answer that better than any purchased list, and all of them are public.

## What it ran like

The original ran on a small Linux server from cron, daily from May 11 to July 23, 2026: 74 runs. Across those runs it pulled about 1,450 items, 587 of them new after de-duplication.

Most of what I learned came from things breaking:

- **Hiring signals.** Indeed's RSS feeds stopped working (403s and 404s). I rebuilt that source on news coverage of leadership appointments.
- **Warning letters.** FDA's warning letter listing renders client side, so a plain fetch gets nothing. Trade press covers new letters within a day or two, so the source reads that coverage instead.
- **Contact lookups.** The Hunter quota ran out. I moved contact lookups to Apollo.
- **Outreach drafts.** These worked for the first nine days and produced 36 drafts. From May 24 the mailbox API started returning empty responses. The pipeline logged one line per lead and carried on, so for two months the run looked healthy and produced no drafts. Nothing in the setup was watching for it. That was the most useful failure, and most of the changes below come from it.
- **Classification.** It failed on four days in July. On one of them the model returned malformed JSON. The run exited before saving state, so those signals came back the next day instead of being lost.
- **CFIA feed.** When I rebuilt this in December, CFIA had moved its recall feed. The old URL returns 404.

## What changed in this version

This is a cleaned-up rewrite, not the original code. It has no employer product names and no keys. The ICP lives in a config file. It also writes drafts to a file instead of putting them in a mailbox.

- Each source runs on its own. A dead feed is recorded in the run summary and doesn't stop the others.
- Every run writes `summary.json` and exits non-zero if anything went wrong, so systemd can trigger an alert.
- A separate health check on its own timer alerts when a run failed, a source died, or no run happened at all. A cron job that stops running never raises an error of its own.
- If the model returns something that isn't valid JSON, the batch is split in half and retried, down to single items. Only the item that still fails gets a keyword-rules score. Without an API key the whole run falls back to rules, and the digest still goes out.
- An empty or truncated draft is an error, not a skipped line in a log.
- Contact lookup quota and auth errors are raised instead of being returned as "no contacts".
- Signals are marked as seen only after the digest is written, and the state file is replaced atomically.
- openFDA lists one row per product, so a single recall can show up as twelve. Those rows are grouped into one line per company and event.

## How it works

```
sources (FDA RSS, CFIA RSS, openFDA, warning-letter coverage, trade news, leadership hires)
  -> dedupe against data/seen.json
  -> score against icp.json (Claude, with keyword rules as the fallback)
  -> contacts for the top leads (Hunter, optional)
  -> drafts.md for review
  -> digest.html, optionally emailed
  -> summary.json, health check alerts on problems
```

A line from a real run on December 12, 2026, with keyword-only scoring:

```
recall | La Leyenda    | La Leyenda brand Sheep Cheese with Espelette Pepper recalled due to Listeria | medium 8
recall | ALDI INC.     | ALDI INC.: 2 products recalled (Priano Protein Carbonara Tortelloni ...)     | medium 6
hire   | National Confectioners | National Confectioners Hires Ryan Guthrie as EVP of Regulatory Affairs | medium 6
```

## Running it

```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp icp.example.json icp.json        # describe who you sell to
cp .env.example .env                # all keys are optional
python -m radar.run --dry-run --no-llm
```

Output lands in `data/runs/<date>/`: `signals.json`, `scored.json`, `drafts.md`, `digest.html` and `summary.json`.

To schedule it, use `deploy/` for the systemd service, the daily timer, and the failure alert with its noon health-check timer.

Tests: `pip install -r requirements-dev.txt && pytest`

## Layout

```
radar/sources.py   the six sources, plus de-duplication
radar/score.py     ICP scoring, batch splitting, rules fallback
radar/contacts.py  champion and buyer lookup
radar/drafts.py    first-touch drafts, written to a file
radar/digest.py    HTML digest and optional SMTP send
radar/run.py       the daily run and its summary
radar/health.py    alerting on failed or missing runs
```

MIT licensed.
