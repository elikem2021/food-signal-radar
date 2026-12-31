# food-signal-radar

Every morning this pulls food recalls, FDA warning letter coverage, trade news and leadership hires from public sources. It throws out what it has already seen and scores the rest against an ideal customer profile. For the best leads it finds a likely champion and buyer, writes a first-touch email for a person to review, and sends one digest.

I built the first version in May 2026, when I was the North American business development manager at a food compliance software company. I had a territory and no inherited book of accounts. The question I needed answered every morning was which food companies had just had a problem my product would have caught, and who there owned it. Recalls, warning letters and new heads of food safety answer that better than any purchased list, and all of them are public.

## Where the signals come from

The original ran every morning on a small Linux server. Choosing the sources took the most work:

- **Warning letters.** FDA's listing renders in the browser, so a plain fetch gets nothing. Trade press covers new letters within a day or two, so the radar reads that coverage instead.
- **Leadership hires.** News coverage of appointments names the person and the company, which gives a rep someone to contact.
- **Recalls.** openFDA lists one row per product, so a single recall can show up many times. Those rows are grouped into one line per company and event.

## Built to run unattended

This version is a full rewrite with the ICP in a config file, so it can be pointed at any seller.

- **Independent sources.** Each source runs on its own, so one dead feed never stops the others.
- **Monitoring.** Every run writes `summary.json` and exits non-zero on any problem, so systemd can trigger an alert. A separate health check alerts when a run fails, a source dies, or no run happens at all.
- **Model fallback.** If the model returns something that isn't valid JSON, the batch is split in half and retried, down to single items. Anything left gets a keyword-rules score. Without an API key the whole run uses rules, and the digest still goes out.
- **Checked drafts.** Drafts go to a file for a person to review. Empty or truncated ones are raised as errors.
- **Visible lookup errors.** Contact quota and auth errors are raised, never reported as "no contacts".
- **Safe state.** Signals are marked as seen only after the digest is written, and the state file is replaced atomically, so an interrupted run loses nothing.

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
