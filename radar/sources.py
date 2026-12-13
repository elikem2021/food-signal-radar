"""Each source returns a list of signals in the same shape:

    {"id", "kind", "source", "title", "summary", "company", "url", "date", "detail"}

A source that fails raises. run.py catches it per source, so one dead feed
never takes the others down, but it does show up in the run summary.
"""
import hashlib
import re
from datetime import datetime, timedelta, timezone

from . import feeds, rules
from .http import TIMEOUT

FDA_RECALLS_RSS = "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/recalls/rss.xml"
CFIA_RECALLS_RSS = "https://recalls-rappels.canada.ca/en/feed/cfia-alerts-recalls"
OPENFDA_FOOD = "https://api.fda.gov/food/enforcement.json"

TRADE_FEEDS = [
    ("Food Safety News", "https://www.foodsafetynews.com/feed/"),
    ("Food Navigator USA", "https://www.foodnavigator-usa.com/arc/outboundfeeds/rss/"),
    ("Food Dive", "https://www.fooddive.com/feeds/news/"),
    ("Food Industry Executive", "https://foodindustryexecutive.com/feed/"),
]

WARNING_LETTER_QUERIES = [
    '"FDA warning letter" food',
    '"warning letter" food manufacturer OR processor OR facility',
    '"warning letter" FSMA OR HACCP OR FSVP',
]

HIRE_QUERIES = [
    '"food safety" director OR VP appointed OR names OR hires',
    '"quality" director OR VP food OR beverage appoints OR names',
    '"regulatory affairs" food OR beverage appoints OR names',
]


def _id(*parts: str) -> str:
    key = "|".join(p.strip().lower() for p in parts if p)
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def _signal(kind, source, title, summary, company, url, date, **detail):
    return {
        "id": _id(url or title, date if not url else ""),
        "kind": kind,
        "source": source,
        "title": title,
        "summary": summary,
        "company": company,
        "url": url,
        "date": date,
        "detail": detail,
    }


def _get(http, url, **kw):
    r = http.get(url, timeout=TIMEOUT, **kw)
    r.raise_for_status()
    return r


def fda_recalls(http, since: datetime) -> list[dict]:
    out = []
    for item in feeds.rss_items(_get(http, FDA_RECALLS_RSS).text, since):
        text = f"{item['title']} {item['description']}"
        if not rules.is_food(text):
            continue
        out.append(_signal(
            "recall", "FDA", item["title"], item["description"],
            rules.recall_company(item["title"]), item["url"], item["published"].date().isoformat(),
        ))
    return out


def cfia_recalls(http, since: datetime) -> list[dict]:
    out = []
    for item in feeds.rss_items(_get(http, CFIA_RECALLS_RSS).text, since):
        text = " ".join([item["title"], item["description"], *item["categories"]])
        if "food" not in text.lower() and not rules.is_food(text):
            continue
        out.append(_signal(
            "recall", "CFIA", item["title"], item["description"],
            rules.recall_company(item["title"]), item["url"], item["published"].date().isoformat(),
        ))
    return out


def openfda_enforcement(http, since: datetime) -> list[dict]:
    today = datetime.now(timezone.utc)
    window = f"report_date:[{since:%Y%m%d}+TO+{today:%Y%m%d}]"
    # requests would encode the '+' and the brackets; openFDA wants them literal.
    r = http.get(f"{OPENFDA_FOOD}?search={window}&limit=100", timeout=TIMEOUT)
    if r.status_code == 404:  # openFDA answers 404 when nothing matches
        return []
    r.raise_for_status()
    # One recall event often covers a dozen SKUs. Group them so the digest
    # shows one line per company and event, not one per product.
    events: dict[tuple, list[dict]] = {}
    for rec in r.json().get("results", []):
        events.setdefault((rec.get("recalling_firm", ""), rec.get("event_id", "")), []).append(rec)
    out = []
    for (firm, event_id), recs in events.items():
        first = recs[0]
        date = first.get("report_date", "")
        products = [x.get("product_description", "")[:120] for x in recs]
        title = products[0] if len(recs) == 1 else f"{firm}: {len(recs)} products recalled ({products[0][:80]}...)"
        out.append(_signal(
            "recall", "openFDA", title,
            first.get("reason_for_recall", "")[:500], firm,
            f'{OPENFDA_FOOD}?search=event_id:"{event_id}"',
            f"{date[:4]}-{date[4:6]}-{date[6:]}" if len(date) == 8 else "",
            classification=first.get("classification", ""),
            distribution=first.get("distribution_pattern", "")[:200],
            state=first.get("state", ""),
            products=len(recs),
        ))
    return out


def warning_letters(http, since: datetime) -> list[dict]:
    # FDA's own warning letter listing is rendered client side, so this reads
    # trade-press coverage instead. It usually lands within a day or two.
    out = []
    for query in WARNING_LETTER_QUERIES:
        for item in feeds.rss_items(_get(http, feeds.google_news_url(query)).text, since):
            text = f"{item['title']} {item['description']}".lower()
            if "warning letter" not in text or not rules.is_food(text):
                continue
            out.append(_signal(
                "warning_letter", "Warning letter coverage", item["title"], item["description"],
                rules.warning_company(item["title"]), item["url"], item["published"].date().isoformat(),
            ))
    return out


def trade_news(http, since: datetime) -> list[dict]:
    out = []
    for name, url in TRADE_FEEDS:
        for item in feeds.rss_items(_get(http, url).text, since):
            if not rules.is_news_trigger(item["title"], item["description"]):
                continue
            out.append(_signal(
                "news", name, item["title"], item["description"], "",
                item["url"], item["published"].date().isoformat(),
            ))
    return out


def leadership_hires(http, since: datetime) -> list[dict]:
    # A new head of food safety or quality usually means the team is about to
    # change how it works, which makes it the best time to start a conversation.
    out = []
    for query in HIRE_QUERIES:
        for item in feeds.rss_items(_get(http, feeds.google_news_url(query)).text, since):
            company, role = rules.hire(item["title"])
            if not company or not re.search(rules.HIRE_ROLES, role, re.I):
                continue
            if not rules.is_food(f"{item['title']} {item['description']}"):
                continue
            out.append(_signal(
                "hire", "Leadership hire", item["title"], item["description"], company,
                item["url"], item["published"].date().isoformat(), role=role,
            ))
    return out


# name, function, how many days back to look
SOURCES = [
    ("fda_recalls", fda_recalls, 7),
    ("cfia_recalls", cfia_recalls, 7),
    ("openfda", openfda_enforcement, 14),
    ("warning_letters", warning_letters, 14),
    ("trade_news", trade_news, 3),
    ("leadership_hires", leadership_hires, 7),
]


def since_days(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


def dedupe(signals: list[dict]) -> list[dict]:
    """Drop repeats by id and by normalized headline (Google News repeats stories across queries)."""
    seen_ids, seen_titles, out = set(), set(), []
    for s in signals:
        title_key = re.sub(r"\W+", "", s["title"].lower())[:70]
        if s["id"] in seen_ids or (title_key and title_key in seen_titles):
            continue
        seen_ids.add(s["id"])
        if title_key:
            seen_titles.add(title_key)
        out.append(s)
    return out
