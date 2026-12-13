"""Find a likely champion and a likely buyer at a company with Hunter's domain search."""
import os

from .http import TIMEOUT

HUNTER_URL = "https://api.hunter.io/v2/domain-search"


class ContactError(Exception):
    pass


def find(http, company: str, personas: dict) -> list[dict]:
    key = os.environ.get("HUNTER_API_KEY")
    if not key or not company:
        return []
    r = http.get(HUNTER_URL, params={"company": company, "api_key": key, "limit": 20}, timeout=TIMEOUT)
    if r.status_code in (401, 403, 429):
        # Quota or key problems are worth stopping for. Silently returning
        # nothing here is how a pipeline ends up drafting emails to nobody.
        raise ContactError(f"Hunter returned {r.status_code}: {r.text[:200]}")
    r.raise_for_status()
    people = r.json().get("data", {}).get("emails", [])
    picked = []
    for role, keywords in personas.items():
        for p in people:
            title = (p.get("position") or "").lower()
            if p.get("value") and any(k in title for k in keywords):
                picked.append({
                    "role": role,
                    "name": " ".join(x for x in (p.get("first_name"), p.get("last_name")) if x),
                    "title": p.get("position") or "",
                    "email": p["value"],
                    "confidence": p.get("confidence"),
                })
                break
    return picked
