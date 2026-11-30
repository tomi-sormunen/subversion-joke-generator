"""Fetch recent articles from RSS feeds."""

import calendar
import html
import re
import sys
import time
from dataclasses import dataclass

import feedparser

_TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class Article:
    title: str
    summary: str
    link: str
    source: str
    published: str  # ISO 8601 UTC from feeds; YYYY-MM-DD or "" from research


def _clean(text: str) -> str:
    return " ".join(html.unescape(_TAG_RE.sub("", text)).split())


def fetch_feed(name: str, url: str, limit: int, max_age_hours: int) -> list[Article]:
    parsed = feedparser.parse(url)
    if parsed.bozo and not parsed.entries:
        raise RuntimeError(f"Feed {name!r} failed: {parsed.bozo_exception}")
    cutoff = time.time() - max_age_hours * 3600
    articles = []
    for entry in parsed.entries:
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        if stamp is None:
            continue
        epoch = calendar.timegm(stamp)
        if epoch < cutoff:
            continue
        articles.append(
            Article(
                title=_clean(entry.title),
                summary=_clean(entry.get("summary", ""))[:400],
                link=entry.link,
                source=name,
                published=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch)),
            )
        )
        if len(articles) == limit:
            break
    return articles


def fetch_all(feeds: list[dict], limit: int, max_age_hours: int) -> list[Article]:
    """Fetch every feed. A single broken feed is reported but doesn't stop the run;
    getting no articles at all does."""
    articles: list[Article] = []
    for feed in feeds:
        try:
            articles += fetch_feed(feed["name"], feed["url"], limit, max_age_hours)
        except RuntimeError as err:
            print(f"WARNING: {err}", file=sys.stderr)
    if not articles:
        raise RuntimeError("No articles fetched from any feed.")
    seen: set[str] = set()
    unique = []
    for a in articles:
        if a.link not in seen:
            seen.add(a.link)
            unique.append(a)
    return unique
