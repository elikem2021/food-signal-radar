from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode

from bs4 import BeautifulSoup


def google_news_url(query: str) -> str:
    return "https://news.google.com/rss/search?" + urlencode(
        {"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"}
    )


def parse_date(text: str | None) -> datetime | None:
    if not text:
        return None
    text = text.strip()
    try:
        dt = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def strip_html(text: str, limit: int = 600) -> str:
    return BeautifulSoup(text or "", "html.parser").get_text(" ", strip=True)[:limit]


def rss_items(xml: str, since: datetime):
    """Yield the RSS items published on or after `since`.

    Items without a parseable date are skipped. Feeds that change their date
    format would otherwise flood the digest with old stories.
    """
    soup = BeautifulSoup(xml, "xml")
    for item in soup.find_all("item"):
        def first(*names):
            for name in names:
                tag = item.find(name)
                if tag is not None and tag.text and tag.text.strip():
                    return tag.text.strip()
            return ""

        published = parse_date(first("pubDate", "date"))
        if published is None or published < since:
            continue
        yield {
            "title": first("title"),
            "url": first("link", "guid"),
            "published": published,
            "description": strip_html(first("description", "summary", "encoded")),
            "categories": [c.text.strip().lower() for c in item.find_all("category")],
        }
