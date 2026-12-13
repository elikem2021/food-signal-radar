"""Score each signal against the ICP in icp.json.

The model does the judgment calls (is this company the right size, what gap
does this recall point to). If the model is unreachable, or a batch comes back
as something that isn't valid JSON, the batch is split and retried, and
anything still failing gets a rules-only score so the digest still goes out.
"""
import json
import re

from . import llm, rules

FIT = ("high", "medium", "low")
BATCH = 15

SYSTEM = """You qualify sales signals for {seller}.

What we sell: {offer}
Who we sell to: {target}
Not a fit: {exclude}

For every signal, return an object with:
  fit: "high" | "medium" | "low"
  severity: integer 1-10 (how serious the event is for the company involved)
  company: the company the signal is about, or "" if none is named
  company_size: "small" | "mid" | "large" | "unknown"
  reason: one sentence on why this is or isn't worth a call
  angle: one open question a rep could ask that company about this event

Return only a JSON array with one object per signal, in the order given."""


class ScoreError(Exception):
    pass


def _prompt(batch: list[dict]) -> str:
    lines = []
    for i, s in enumerate(batch, 1):
        detail = "; ".join(f"{k}: {v}" for k, v in s.get("detail", {}).items() if v)
        lines.append(
            f"#{i} [{s['kind']} / {s['source']} / {s['date']}]\n"
            f"Title: {s['title']}\nCompany: {s['company'] or 'unknown'}\n"
            f"Summary: {s['summary']}\n{detail}"
        )
    return f"{len(batch)} signals:\n\n" + "\n\n".join(lines)


def parse_array(text: str, expected: int) -> list[dict]:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip()).strip()
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end == -1:
        raise ScoreError("no JSON array in response")
    data = json.loads(text[start:end + 1])
    if not isinstance(data, list) or len(data) != expected:
        raise ScoreError(f"expected {expected} objects, got {len(data) if isinstance(data, list) else 'non-list'}")
    return data


def rules_score(signal: dict) -> dict:
    severity = {"recall": 6, "warning_letter": 7, "hire": 6, "news": 3}.get(signal["kind"], 3)
    text = f"{signal['title']} {signal['summary']}".lower()
    if any(w in text for w in ("listeria", "salmonella", "e. coli", "botulism", "class i")):
        severity += 2
    fit = "medium" if severity >= 6 and signal["company"] else "low"
    return {
        "fit": fit, "severity": min(severity, 10), "company": signal["company"],
        "company_size": "unknown", "reason": "Scored by keyword rules, not reviewed by the model.",
        "angle": "", "scored_by": "rules",
    }


def _clean(result: dict, signal: dict) -> dict:
    fit = str(result.get("fit", "")).lower()
    try:
        severity = max(1, min(10, int(result.get("severity", 0))))
    except (TypeError, ValueError):
        severity = rules_score(signal)["severity"]
    return {
        "fit": fit if fit in FIT else "low",
        "severity": severity,
        "company": signal["company"] or str(result.get("company") or ""),
        "company_size": str(result.get("company_size") or "unknown"),
        "reason": str(result.get("reason") or ""),
        "angle": str(result.get("angle") or ""),
        "scored_by": "model",
    }


def _score_batch(batch, system, errors, complete):
    try:
        results = parse_array(complete(system, _prompt(batch)), len(batch))
        return [_clean(r if isinstance(r, dict) else {}, s) for r, s in zip(results, batch)]
    except llm.LLMUnavailable:
        raise
    except Exception as exc:  # bad JSON, wrong length, HTTP error
        if len(batch) == 1:
            errors.append(f"{batch[0]['id']}: {exc}")
            return [rules_score(batch[0])]
        mid = len(batch) // 2
        return (_score_batch(batch[:mid], system, errors, complete)
                + _score_batch(batch[mid:], system, errors, complete))


def score(signals: list[dict], icp: dict, use_llm: bool = True, complete=llm.complete):
    """Return (scored signals, list of error strings)."""
    errors: list[str] = []
    system = SYSTEM.format(
        seller=icp["seller"], offer="; ".join(icp["offer"]),
        target=icp["target"], exclude="; ".join(icp["exclude"]),
    )
    scored = []
    for i in range(0, len(signals), BATCH):
        batch = signals[i:i + BATCH]
        if use_llm:
            try:
                results = _score_batch(batch, system, errors, complete)
            except llm.LLMUnavailable as exc:
                errors.append(str(exc))
                use_llm = False
        if not use_llm:
            results = [rules_score(s) for s in batch]
        scored.extend({**s, **r} for s, r in zip(batch, results))
    scored.sort(key=lambda s: (FIT.index(s["fit"]), -s["severity"]))
    return scored, errors
