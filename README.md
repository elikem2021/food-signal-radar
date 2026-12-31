# food-signal-radar

A daily lead finder for reps who sell to food companies.

Every morning it finds food companies that just had a recall, an FDA warning letter or a new food safety leader, and sends you a short list of who to contact and why.

## What it does

- Pulls recalls, warning letter coverage, trade news and leadership hires from public sources
- Scores each one against your ideal customer profile
- Finds a likely champion and buyer at the best-fit companies
- Drafts a first email for you to review
- Sends it all in one morning digest

## Run it

```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp icp.example.json icp.json        # describe who you sell to
cp .env.example .env                # all keys are optional
python -m radar.run --dry-run --no-llm
```

Results are saved in `data/runs/<date>/`. To run it every morning, use the systemd files in `deploy/`.

Built with Python and Claude by [Eli Agbodovie](https://www.linkedin.com/in/eli-agbodovie). MIT licensed.
