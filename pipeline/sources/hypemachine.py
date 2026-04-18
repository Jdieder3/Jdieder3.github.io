"""Hype Machine candidate source: public RSS of latest popular tracks."""
from __future__ import annotations

import datetime as dt
import logging

log = logging.getLogger(__name__)

FEEDS = [
    # Most-loved tracks in the last 3 days.
    ("https://hypem.com/feed/popular/3day", "popular-3day"),
    # Latest blogged tracks.
    ("https://hypem.com/feed/latest", "latest"),
]


def fetch(limit: int = 100) -> list[dict]:
    try:
        import feedparser
    except ImportError:
        log.warning("feedparser not installed; skipping hypemachine source")
        return []

    results: list[dict] = []
    per_feed = max(1, limit // len(FEEDS))

    for url, label in FEEDS:
        try:
            feed = feedparser.parse(url)
        except Exception as e:
            log.warning("hypem feed %s failed: %s", label, e)
            continue

        for entry in feed.entries[:per_feed]:
            link = getattr(entry, "link", None)
            raw_title = getattr(entry, "title", "") or ""
            if not link or not raw_title:
                continue

            # Hype Machine titles are "Artist – Track" (en-dash).
            parts = raw_title.split(" – ", 1) if " – " in raw_title else raw_title.split(" - ", 1)
            if len(parts) == 2:
                artist, title = parts[0].strip(), parts[1].strip()
            else:
                artist, title = "", raw_title.strip()

            published = getattr(entry, "published_parsed", None)
            if published:
                first_seen = dt.date(published.tm_year, published.tm_mon, published.tm_mday).isoformat()
            else:
                first_seen = dt.date.today().isoformat()

            results.append(
                {
                    "platform": "hypemachine",
                    "source_feed": label,
                    "url": link,
                    "artist": artist,
                    "title": title,
                    "tags": ["hypemachine", label],
                    "first_seen": first_seen,
                    "velocity": 1.0 if label == "latest" else 3.0,  # popular-3day gets higher weight
                }
            )

    log.info("hypemachine: %d candidates", len(results))
    return results
